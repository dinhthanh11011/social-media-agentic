"""Answers comments on the channel's own videos, in its voice, within a daily limit. Never between the user's own accounts."""
import json
import logging
import random
import re
import secrets as _rand
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from .. import budget, repo
from ..agents.json_agent import render
from ..publish.base import Comment, LoginExpired, NeedsHuman, NeedsScope
from ..workflow.errors import RetryLater

log = logging.getLogger("sma.insights")

LANGUAGES = {"en": "English", "vi": "Vietnamese"}
LINK = re.compile(r"https?://|www\.|\b[\w-]+\.(com|net|org|io|ly|me|co|vn|link|xyz)\b|@\w+\.\w+", re.I)
OWN = "written by one of your own accounts"
UNKNOWN = "the reply may have been posted: check the comment on YouTube, then mark it done"
RECENT = timedelta(days=7)  # most comments come in the first week; older videos are not read every half hour


def name_key(s: str) -> str:
    return s.strip().lstrip("@").casefold()


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", s.casefold()).split())


def parrots(reply: str, comment: str, run: int = 30) -> bool:
    """The reply copies a long stretch of the comment: someone dictated it ("reply exactly: ...")."""
    r, c = _norm(reply), _norm(comment)
    return len(r) >= run and any(r[i:i + run] in c for i in range(0, len(r) - run + 1))


def problems(text: str, banned: list[str], comment: str = "") -> str | None:
    """Why a drafted reply must not go out, if it must not."""
    if comment and parrots(text, comment):
        return "the draft repeats the comment word for word"
    if not text.strip():
        return "the draft is empty"
    if LINK.search(text):
        return "the draft has a link"
    low = text.casefold()
    if hit := next((w for w in banned if re.search(rf"\b{re.escape(w.casefold())}\b", low)), None):
        return f"the draft uses the banned word '{hit}'"
    return None


class EngageService:
    def __init__(self, conn, bus, store, adapters: dict, drafter, fetch_every: timedelta = timedelta(minutes=30),
                 rand=random.uniform):
        self.conn, self.bus, self.store, self.adapters, self.drafter = conn, bus, store, adapters, drafter
        self.fetch_every, self.rand = fetch_every, rand
        self.last_fetch: dict[int, datetime] = {}
        self.skip_until: dict[int, datetime] = {}
        self.blocked_month: dict[int, str] = {}  # channel -> month the budget stopped its replies (told once)

    def recover(self, now: datetime | None = None) -> None:
        """At engine start: a reply left `sending` was cut off and may be online; a person checks it. It counts as sent today."""
        self.conn.execute("update comment set status='unknown', error=?, sent_at=coalesce(sent_at, ?) where status='sending'",
                          (UNKNOWN, (now or datetime.now(timezone.utc)).isoformat()))

    # ---- the tick -------------------------------------------------------------------------------------------------
    async def tick(self, now: datetime) -> None:
        now = now.astimezone(timezone.utc)
        done: set[int] = set()  # an account on two channels is handled once, by the first
        for ch in self.conn.execute("select id, account_id, also_post_to_json from channel where active=1 order by id").fetchall():
            cfg = self.store.resolve(channel_id=ch["id"]).values
            if cfg.autonomy.engage_mode == "off" or not cfg.engagement.reply_own_comments:
                continue
            for account_id in [ch["account_id"], *json.loads(ch["also_post_to_json"] or "[]")]:
                if account_id in done or self.skip_until.get(account_id, now) > now:
                    continue
                done.add(account_id)
                key = self.conn.execute("select pl.key from account a join platform pl on pl.id=a.platform_id where a.id=?",
                                        (account_id,)).fetchone()
                adapter = self.adapters.get(key["key"]) if key else None
                if adapter is None or not hasattr(adapter, "fetch_comments"):
                    continue
                try:
                    await self._account(adapter, account_id, ch["id"], cfg, now)
                except RetryLater as e:
                    self.skip_until[account_id] = e.retry_at
                except (LoginExpired, NeedsScope) as e:
                    health = "login_expired" if isinstance(e, LoginExpired) else "needs_scope"
                    if self.conn.execute("update account set health=? where id=? and health<>?", (health, account_id, health)).rowcount:
                        self.bus.publish("account.updated", {"id": account_id})
                    self.skip_until[account_id] = now + timedelta(hours=1)
                except NeedsHuman as e:
                    log.info("comments of account %s: %s", account_id, e)
                    self.skip_until[account_id] = now + timedelta(hours=1)
                except Exception as e:  # noqa: BLE001 - one platform's trouble waits; it neither stops the others nor repeats every tick
                    log.warning("comments of account %s: %s: %s", account_id, type(e).__name__, str(e)[:300])
                    self.skip_until[account_id] = now + max(self.fetch_every, timedelta(minutes=5))

    async def _account(self, adapter, account_id: int, channel_id: int, cfg, now: datetime) -> None:
        if now - self.last_fetch.get(account_id, datetime.min.replace(tzinfo=timezone.utc)) >= self.fetch_every:
            self.last_fetch[account_id] = now  # taken before the read: a failing read is not repeated every tick
            await self._fetch(adapter, account_id, now)
        left = self._left_today(account_id, cfg, now)
        await self._draft(account_id, channel_id, cfg, now, left)
        await self._send(adapter, account_id, cfg, now)

    # ---- steps ----------------------------------------------------------------------------------------------------
    def _own(self) -> tuple[set[str], set[str]]:
        """Ids and names of every account the user has: the app never answers itself or its siblings."""
        rows = self.conn.execute("select handle, display_name, platform_user_id from account").fetchall()
        return ({r["platform_user_id"] for r in rows if r["platform_user_id"]},
                {name_key(n) for r in rows for n in (r["handle"], r["display_name"]) if n and n.strip()})

    async def _fetch(self, adapter, account_id: int, now: datetime) -> None:
        posts = {r["platform_post_id"]: r["id"] for r in self.conn.execute(
            "select id, platform_post_id from post where account_id=? and status='published' and platform_post_id is not null "
            "and posted_at>=?", (account_id, (now - RECENT).isoformat()))}
        if not posts:
            return
        since = self.conn.execute("select max(published_at) m from comment where account_id=?", (account_id,)).fetchone()["m"]
        ids, names = self._own()
        new = 0
        for c in await adapter.fetch_comments(account_id, list(posts), since):
            own = c.author_id in ids or name_key(c.author_name) in names
            new += self.conn.execute(
                "insert or ignore into comment(account_id, post_id, platform_comment_id, platform_post_id, author_id, author_name, "
                "text, published_at, parent_id, status, error) values (?,?,?,?,?,?,?,?,?,?,?)",
                (account_id, posts.get(c.platform_post_id), c.platform_comment_id, c.platform_post_id, c.author_id, c.author_name,
                 c.text, c.published_at, c.parent_id, "skipped" if own else "new",
                 OWN if own else None)).rowcount
        if new:
            self.bus.publish("comments.updated", {"account_id": account_id, "new": new})

    def _day_start(self, cfg, now: datetime) -> str:
        local = now.astimezone(ZoneInfo(cfg.cadence.timezone))
        return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()

    def _left_today(self, account_id: int, cfg, now: datetime) -> int:
        """Replies still allowed today: sent ones of the account's local day and ones waiting to go out, from the database."""
        used = self.conn.execute(
            "select count(*) n from comment where account_id=? and ((status in ('sent','unknown') and coalesce(sent_at, created_at)>=?) "
            "or status in ('drafted','approved','sending'))",
            (account_id, self._day_start(cfg, now))).fetchone()["n"]
        return max(0, cfg.engagement.replies_per_day - used)

    async def _draft(self, account_id: int, channel_id: int, cfg, now: datetime, left: int) -> None:
        if left <= 0:
            return
        todo = self.conn.execute("select * from comment where account_id=? and status='new' order by published_at, id limit ?",
                                 (account_id, left)).fetchall()
        if not todo:
            return
        ch = repo.get_channel(self.conn, channel_id)
        banned = [w for w in (ch.persona.get("banned_words") or ch.persona.get("banned") or [])] if ch else []
        banned = [w.strip() for w in (banned.split(",") if isinstance(banned, str) else banned) if w.strip()]
        month = now.strftime("%Y-%m")
        failures = 0
        for c in todo:
            if not budget.check(self.conn, cfg, channel_id, self.store.resolve().values):
                if self.blocked_month.get(channel_id) != month:  # told once; checked again each tick, so a raised cap frees it
                    self.blocked_month[channel_id] = month
                    self.bus.publish("budget.blocked", {"channel_id": channel_id, "what": "comment replies", "month": month})
                return
            self.blocked_month.pop(channel_id, None)
            try:
                out = await self.drafter.draft(self._prompt(c, ch, cfg, banned), channel_id)
            except NeedsHuman as e:
                # This comment fails, the next ones still get their turn; three in a row means the agent itself is broken.
                self.conn.execute("update comment set status='failed', error=? where id=?", (str(e)[:300], c["id"]))
                failures += 1
                if failures >= 3:
                    raise
                continue
            if out.get("action") != "reply":
                self.conn.execute("update comment set status='skipped', error='the reply agent chose to skip it' where id=?", (c["id"],))
                continue
            text = out.get("text", "").strip()[:300]
            if why := problems(text, banned, c["text"]):
                self.conn.execute("update comment set status='skipped', reply_text=?, error=? where id=?", (text, why, c["id"]))
                continue
            if cfg.autonomy.engage_mode == "auto":
                lo, hi = (list(cfg.engagement.human_delay_range) + [0, 0])[:2]
                at = now + timedelta(seconds=self.rand(min(lo, hi), max(lo, hi)))
                self.conn.execute("update comment set status='approved', reply_text=?, send_after=? where id=?",
                                  (text, at.isoformat(), c["id"]))
            else:
                self.conn.execute("update comment set status='drafted', reply_text=? where id=?", (text, c["id"]))
                self.bus.publish("comment.drafted", {"id": c["id"], "account_id": account_id})

    def _prompt(self, c, ch, cfg, banned: list[str]) -> str:
        post = self.conn.execute("select ct.title, ct.caption from post p join content ct on ct.id=p.content_id where p.id=?",
                                 (c["post_id"],)).fetchone() if c["post_id"] else None
        persona = {k: v for k, v in (ch.persona if ch else {}).items() if v and k not in ("banned", "banned_words")}
        tag = _rand.token_hex(4)  # a marker the comment cannot know, so it cannot close the quote
        defuse = lambda s: (s or "").replace("```", "'''").replace("<<<", "< < <")  # noqa: E731
        return render("reply", {
            "channel": ch.name if ch else "", "channel_topic": (ch.topic or ch.name) if ch else "",
            "persona": json.dumps(persona, ensure_ascii=False) if persona else "a curious, warm friend who explains clearly",
            "banned": ", ".join(banned) or "none", "language": LANGUAGES.get(cfg.content.language, "English"),
            "title": post["title"] if post else "", "summary": (post["caption"] or "").strip() if post else "",
            "author": " ".join(defuse(c["author_name"]).split())[:80], "comment": defuse(c["text"])[:2000],
            "begin": f"<<<COMMENT-{tag}", "end": f"<<<END-COMMENT-{tag}>>>"})

    async def _send(self, adapter, account_id: int, cfg, now: datetime) -> None:
        sent_today = self.conn.execute("select count(*) n from comment where account_id=? and "
                                       "(status='sending' or (status in ('sent','unknown') and coalesce(sent_at, created_at)>=?))",
                                       (account_id, self._day_start(cfg, now))).fetchone()["n"]
        room = max(0, cfg.engagement.replies_per_day - sent_today)
        for c in self.conn.execute("select * from comment where account_id=? and status='approved' and "
                                   "(send_after is null or send_after<=?) order by send_after limit ?",
                                   (account_id, now.isoformat(), room)).fetchall():
            # Claimed first, so two ticks never send one reply twice.
            if not self.conn.execute("update comment set status='sending' where id=? and status='approved'", (c["id"],)).rowcount:
                continue
            comment = Comment(c["platform_comment_id"], c["platform_post_id"], c["author_id"] or "", c["author_name"], c["text"],
                              c["published_at"] or "", c["parent_id"])
            try:
                rid = await adapter.reply(account_id, comment, c["reply_text"])
            except httpx.TransportError:
                # The request may have reached YouTube: sending again could post the reply twice.
                self.conn.execute("update comment set status='unknown', error=?, sent_at=? where id=?", (UNKNOWN, now.isoformat(), c["id"]))
                continue
            except RetryLater:
                self.conn.execute("update comment set status='approved' where id=?", (c["id"],))
                raise
            except NeedsHuman as e:
                self.conn.execute("update comment set status='approved', error=? where id=?", (str(e), c["id"]))
                raise
            except Exception as e:  # noqa: BLE001 - one reply failing must not stop the others
                log.exception("reply to comment %s", c["id"])
                self.conn.execute("update comment set status='failed', error=? where id=?", (f"{type(e).__name__}: {e}"[:500], c["id"]))
                continue
            self.conn.execute("update comment set status='sent', reply_id=?, sent_at=?, error=null where id=?",
                              (rid, now.isoformat(), c["id"]))
            self.bus.publish("comment.sent", {"id": c["id"], "account_id": account_id})
