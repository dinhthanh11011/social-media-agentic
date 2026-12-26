"""`rnd_scout`: on a schedule, search the web for free tools and techniques and file them as idea proposals with sources."""
import json
import logging
from datetime import datetime, timedelta, timezone

from .. import budget, paths
from . import state

log = logging.getLogger(__name__)
EVERY = {"daily": timedelta(days=1), "weekly": timedelta(days=7)}
SYSTEM = "You research tools and techniques on the web and report them with sources. Return only the structured output."


def searcher(conn, store):
    from ..agents.asker import ClaudeAsker
    return ClaudeAsker(conn, store, "scout", "rnd_scout", SYSTEM, paths.home() / "scout", tools=["WebSearch", "WebFetch"],
                       title="R&D scout")


class ScoutService(state.Background):
    def __init__(self, conn, bus, store, searcher):
        self.conn, self.bus, self.store, self.searcher = conn, bus, store, searcher

    async def tick(self, now: datetime) -> None:
        every = EVERY.get(self.store.resolve().values.self_improve.rnd_schedule)
        last = state.get(self.conn, "rnd:last")
        if self.busy or every is None or (last and now - datetime.fromisoformat(last) < every):
            return
        state.put(self.conn, "rnd:last", now.astimezone(timezone.utc).isoformat())  # a failure waits for the next turn
        self.start(self._safe(now))  # web searches take minutes: the scheduler goes on meanwhile

    async def _safe(self, now: datetime) -> None:
        try:
            await self.run(now)
        except Exception:  # noqa: BLE001 - the scout must never hold back the scheduler
            log.exception("rnd_scout failed")

    async def run(self, now: datetime) -> int:
        cfg = self.store.resolve().values
        if not budget.check(self.conn, cfg, None, cfg):
            return 0
        from ..agents.json_agent import render
        titles = [r[0] for r in self.conn.execute("select title from proposal order by id desc limit 50")]
        data = await self.searcher.ask(render("rnd_scout", {"known": "; ".join(titles) or "nothing yet"}))
        seen = {r[0].strip().lower() for r in self.conn.execute("select title from proposal")}
        made = 0
        for i in data.get("ideas") or []:
            sources = [s for s in i.get("sources") or [] if s.startswith(("http://", "https://"))]
            title = (i.get("title") or "").strip()
            if not i.get("free") or not sources or not title or title.lower() in seen:
                continue
            seen.add(title.lower())
            pid = self.conn.execute(
                "insert into proposal(kind, title, summary, status, source_json, updated_at) values (?,?,?,'idea',?,?)",
                (i["kind"], title, i.get("summary") or "", json.dumps({"sources": sources, "worth": i.get("worth"),
                                                                     "reason": i.get("reason"), "effort": i.get("effort")}),
                 now.isoformat())).lastrowid
            self.bus.publish("proposal.created", {"id": pid, "kind": i["kind"], "status": "idea", "title": title})
            made += 1
        return made
