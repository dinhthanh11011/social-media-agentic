"""`learn`: once a day per channel, read its numbers, rewrite its playbook, tune a few soft settings, suggest an experiment."""
import json
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .. import budget, paths
from ..improve import proposals, state
from . import experiments

log = logging.getLogger(__name__)

SYSTEM = ("You analyse a channel's video numbers and keep its playbook. Titles are the channel's own. Return only the structured "
          "output.")
READINGS = ("24h", "72h", "7d")


def learner(conn, store):
    from ..agents.asker import ClaudeAsker
    return ClaudeAsker(conn, store, "learn", "learn", SYSTEM, paths.home() / "learn", title="learn from the numbers")


class LearnService(state.Background):
    def __init__(self, conn, bus, store, learner, run_hour: int = 4):
        self.conn, self.bus, self.store, self.learner, self.run_hour = conn, bus, store, learner, run_hour

    async def tick(self, now: datetime) -> None:
        for e in self.conn.execute("select id from experiment where status='running'").fetchall():
            experiments.evaluate(self.conn, e["id"], now)  # free: judges or expires even when the channel has no new numbers
        if self.busy:
            return
        due = []
        for ch in self.conn.execute("select id from channel where active=1 order by id").fetchall():
            cfg = self.store.resolve(channel_id=ch["id"]).values
            local = now.astimezone(ZoneInfo(cfg.cadence.timezone))
            day = local.date().isoformat()
            if local.hour < self.run_hour or state.get(self.conn, f"learn:{ch['id']}") == day:
                continue
            state.put(self.conn, f"learn:{ch['id']}", day)  # once a day, even when it fails: tomorrow tries again
            due.append(ch["id"])
        if due:
            self.start(self._run_all(due, now))  # the agent takes minutes: the scheduler goes on meanwhile

    async def _run_all(self, channels: list[int], now: datetime) -> None:
        for cid in channels:
            try:
                await self.run(cid, now)
            except Exception:  # noqa: BLE001 - one channel's learning must not stop the others
                log.exception("learn failed for channel %s", cid)

    def _newest(self, channel_id: int) -> int:
        return self.conn.execute("select ifnull(max(m.id), 0) from metric_snapshot m join post p on p.id=m.post_id "
                                 "join content c on c.id=p.content_id where c.channel_id=?", (channel_id,)).fetchone()[0]

    async def run(self, channel_id: int, now: datetime, force: bool = False) -> dict:
        newest = self._newest(channel_id)
        if not newest:
            return {"skipped": "no numbers yet"}
        if not force and newest <= int(state.get(self.conn, f"learn_seen:{channel_id}") or 0):
            return {"skipped": "no new numbers"}
        cfg = self.store.resolve(channel_id=channel_id).values
        if not budget.check(self.conn, cfg, channel_id, self.store.resolve().values):
            return {"skipped": "budget"}
        if (e := experiments.running(self.conn, channel_id)) is not None:
            experiments.evaluate(self.conn, e["id"], now)
        data = await self.learner.ask(self._prompt(channel_id, cfg, now), channel_id)
        state.put(self.conn, f"learn_seen:{channel_id}", str(newest))
        return self._apply(channel_id, cfg, data, now)

    def _apply(self, channel_id: int, cfg, data: dict, now: datetime) -> dict:
        out: dict = {"summary": data["summary"], "proposal": None, "experiment": None, "dropped": []}
        kept, dropped = proposals.validate_changes(self.store, channel_id, data.get("soft_changes") or [])
        out["dropped"] = [c.get("key") for c in dropped]
        if dropped:
            log.warning("learn for channel %s dropped changes it may not make: %s", channel_id, out["dropped"])
        old = self.conn.execute("select playbook_md from channel where id=?", (channel_id,)).fetchone()[0] or ""
        playbook = data["playbook_md"].strip() or None
        if playbook == old.strip():
            playbook = None
        mode = cfg.self_improve.soft_changes
        if mode != "off" and (kept or playbook):
            name = self.conn.execute("select name from channel where id=?", (channel_id,)).fetchone()[0]
            pid = proposals.soft(self.conn, channel_id, f"What {name} learned on {now.date().isoformat()}", data["summary"],
                                 kept, playbook)
            if mode == "auto":
                proposals.apply_soft(self.conn, self.store, pid)
                self.bus.publish("channel.updated", {"id": channel_id})
            status = self.conn.execute("select status from proposal where id=?", (pid,)).fetchone()[0]
            self.bus.publish("proposal.created", {"id": pid, "kind": "soft", "status": status, "title": f"What {name} learned"})
            out["proposal"] = pid
        exp = data.get("experiment")
        if exp and cfg.self_improve.experiments_enabled and experiments.running(self.conn, channel_id) is None:
            try:
                out["experiment"] = experiments.create(self.conn, channel_id, exp["dimension"], exp["variants"])
                self.bus.publish("experiment.created", {"id": out["experiment"], "channel_id": channel_id})
            except ValueError as e:
                log.warning("learn suggested an experiment that cannot start: %s", e)
        return out

    def _prompt(self, channel_id: int, cfg, now: datetime) -> str:
        from ..agents.json_agent import render
        from ..steps.common import LANGUAGES
        ch = self.conn.execute("select * from channel where id=?", (channel_id,)).fetchone()
        tz = ZoneInfo(cfg.cadence.timezone)
        values = cfg.model_dump()
        settings = "\n".join(f"- {k}: {json.dumps(proposals._get(values, k), ensure_ascii=False)}" for k in proposals.SOFT_KEYS)
        since = (now - timedelta(days=30)).isoformat()
        lines = []
        for p in self.conn.execute(
                "select p.id, p.posted_at, p.format, pl.key platform, c.title from post p join content c on c.id=p.content_id "
                "join account a on a.id=p.account_id join platform pl on pl.id=a.platform_id "
                "where c.channel_id=? and p.posted_at is not null and p.posted_at >= ? order by p.posted_at desc limit 60",
                (channel_id, since)):
            m = {r["milestone"]: r for r in self.conn.execute(
                "select milestone, views, likes, comments, avg_view_s from metric_snapshot where post_id=?", (p["id"],))}
            def reading(k):
                r = m.get(k)
                return " / ".join("-" if r is None or r[f] is None else str(r[f]) for f in ("views", "likes", "comments", "avg_view_s"))
            hour = datetime.fromisoformat(p["posted_at"]).astimezone(tz).hour
            lines.append(f"- {p['title'] or '(untitled)'} | {p['platform']} | {p['format']} | {hour}:00 | "
                         + " | ".join(f"{k}: {reading(k)}" for k in READINGS))
        followers = ", ".join(f"{r['milestone'][4:]}: {r['followers']}" for r in self.conn.execute(
            "select m.milestone, m.followers from metric_snapshot m join channel c on c.account_id=m.account_id or exists "
            "(select 1 from json_each(c.also_post_to_json) j where j.value=m.account_id) where c.id=? and m.post_id is null "
            "and m.milestone like 'day:%' order by m.milestone desc limit 30", (channel_id,))) or "not read yet"
        return render("learn", {"channel": ch["name"], "channel_topic": ch["topic"] or ch["name"],
                                "language": LANGUAGES[cfg.content.language], "playbook": ch["playbook_md"].strip() or "(empty)",
                                "settings": settings, "videos": "\n".join(lines) or "(none yet)", "followers": followers,
                                "experiment": self._experiment_text(channel_id)})

    def _experiment_text(self, channel_id: int) -> str:
        e = experiments.running(self.conn, channel_id)
        if e is not None:
            vs = json.loads(e["variants_json"])
            return (f"running since {e['created_at'][:10]}, testing {e['dimension']}: "
                    + "; ".join(f"{v['name']} = {v['hint']}" for v in vs) + f" (needs {e['min_per_variant']} posts each with a 72h reading)")
        last = self.conn.execute("select * from experiment where channel_id=? and status='finished' order by id desc limit 1",
                                 (channel_id,)).fetchone()
        if last is not None:
            return f"none running. The last one tested {last['dimension']}; result: {last['result_json']}"
        return "none yet"
