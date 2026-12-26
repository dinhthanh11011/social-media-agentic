"""Reads how published videos do at fixed ages, and each account's followers once a day."""
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ..publish.base import LoginExpired, NeedsHuman, NeedsScope
from ..workflow.errors import RetryLater

log = logging.getLogger("sma.insights")

MILESTONES = {"1h": 1, "24h": 24, "72h": 72, "7d": 168}  # hours after posting


def due_milestones(posted_at: datetime, taken: set[str], now: datetime) -> list[str]:
    """The newest milestone the post has reached, if not taken yet. Older ones that were missed are skipped, not faked."""
    age = (now - posted_at).total_seconds() / 3600
    reached = [m for m, h in MILESTONES.items() if age >= h]
    return [reached[-1]] if reached and reached[-1] not in taken else []


class MetricsService:
    def __init__(self, conn, bus, store, adapters: dict):
        self.conn, self.bus, self.store, self.adapters = conn, bus, store, adapters
        self.skip_until: dict[int, datetime] = {}  # account -> when its platform said to come back
        self.missing_until: dict[int, datetime] = {}  # post -> when to ask again for numbers that did not come

    def _adapter(self, key: str, method: str):
        a = self.adapters.get(key)
        return a if a is not None and hasattr(a, method) else None

    async def _guard(self, account_id: int, now: datetime, call):
        try:
            return await call
        except RetryLater as e:
            self.skip_until[account_id] = e.retry_at
            log.info("metrics for account %s wait until %s: %s", account_id, e.retry_at, e.reason)
        except (LoginExpired, NeedsScope) as e:
            health = "login_expired" if isinstance(e, LoginExpired) else "needs_scope"
            if self.conn.execute("update account set health=? where id=? and health<>?", (health, account_id, health)).rowcount:
                self.bus.publish("account.updated", {"id": account_id})
            self.skip_until[account_id] = now + timedelta(hours=1)  # not again every tick until a person signs in
        except NeedsHuman as e:
            log.info("metrics for account %s: %s", account_id, e)
            self.skip_until[account_id] = now + timedelta(hours=1)
        except Exception as e:  # noqa: BLE001 - one platform's trouble must not stop the others, nor repeat every tick
            log.warning("metrics for account %s: %s: %s", account_id, type(e).__name__, str(e)[:300])
            self.skip_until[account_id] = now + timedelta(minutes=15)
        return None

    async def tick(self, now: datetime) -> None:
        now = now.astimezone(timezone.utc)
        rows = self.conn.execute(
            "select p.id, p.account_id, p.platform_post_id, p.posted_at, c.channel_id, pl.key, "
            "(select group_concat(milestone) from metric_snapshot m where m.post_id=p.id) taken "
            "from post p join content c on c.id=p.content_id join account a on a.id=p.account_id "
            "join platform pl on pl.id=a.platform_id "
            "where p.status='published' and p.platform_post_id is not null and p.posted_at is not null").fetchall()
        due: dict[int, list] = {}
        keys: dict[int, str] = {}
        for r in rows:
            keys[r["account_id"]] = r["key"]
            posted = datetime.fromisoformat(r["posted_at"])
            posted = posted if posted.tzinfo else posted.replace(tzinfo=timezone.utc)
            if self.missing_until.get(r["id"], now) > now:
                continue
            for m in due_milestones(posted, set((r["taken"] or "").split(",")) - {""}, now):
                due.setdefault(r["account_id"], []).append((r, m, (now - posted).total_seconds() / 3600))
        changed = set()
        for account_id, key in keys.items():
            if self.skip_until.get(account_id, now) > now:
                continue
            if (items := due.get(account_id)) and (a := self._adapter(key, "post_metrics")):
                got = await self._guard(account_id, now, a.post_metrics(account_id, [r["platform_post_id"] for r, _, _ in items]))
                for r, m, age in items if got is not None else []:
                    if (x := got.get(r["platform_post_id"])) is None:
                        # No numbers (a TikTok draft never posted, a deleted video): ask again in an hour, and after the
                        # last milestone write an empty row so the post leaves the list.
                        if m == "7d":
                            self.conn.execute("insert or ignore into metric_snapshot(post_id, account_id, channel_id, milestone, "
                                              "age_hours, ts) values (?,?,?,?,?,?)",
                                              (r["id"], account_id, r["channel_id"], m, round(age, 2), now.isoformat()))
                        else:
                            self.missing_until[r["id"]] = now + timedelta(hours=1)
                        continue
                    self.conn.execute(
                        "insert or ignore into metric_snapshot(post_id, account_id, channel_id, milestone, age_hours, ts, views, "
                        "likes, comments, shares, watch_time_s, avg_view_s) values (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (r["id"], account_id, r["channel_id"], m, round(age, 2), now.isoformat(), x.views, x.likes, x.comments,
                         x.shares, x.watch_time_s, x.avg_view_s))
                    changed.add(account_id)
            if self.skip_until.get(account_id, now) > now or not (a := self._adapter(key, "account_metrics")):
                continue
            tz = ZoneInfo(self.store.resolve(account_id=account_id).values.cadence.timezone)
            day = f"day:{now.astimezone(tz).date().isoformat()}"
            if self.conn.execute("select 1 from metric_snapshot where post_id is null and account_id=? and milestone=?",
                                 (account_id, day)).fetchone():
                continue
            if (x := await self._guard(account_id, now, a.account_metrics(account_id))) is not None:
                if x.user_id:
                    self.conn.execute("update account set platform_user_id=? where id=?", (x.user_id, account_id))
                self.conn.execute("insert or ignore into metric_snapshot(account_id, milestone, ts, followers, views) "
                                  "values (?,?,?,?,?)", (account_id, day, now.isoformat(), x.followers, x.views))
                changed.add(account_id)
        for account_id in changed:
            self.bus.publish("metrics.updated", {"account_id": account_id})
