"""Videos made on the cadence's schedule: keep `cadence.lead_days` of videos made ahead for every active channel.

A video counts from the moment its run starts until it is posted, so videos waiting for review fill the buffer too:
while nobody reviews, nothing new is made (and nothing is spent). Runs that fail fast cannot loop: at most one start
an hour, and at most a day's videos + 1 a day."""
import json
import logging
import math
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .. import budget
from ..config.schema import Cadence
from . import review

log = logging.getLogger("sma.producer")
ACTIVE_RUNS = ("queued", "running", "waiting_limit", "waiting_approval")
WAITING = ("needs_review", "ready", "scheduled")
GAP = timedelta(minutes=60)


def wanted(cad: Cadence) -> int:
    if cad.videos <= 0:
        return 0
    return max(1, math.ceil(cad.videos * cad.lead_days / cad.days))


def pending(conn, channel_id: int) -> int:
    """Videos on their way: runs still working and videos not yet posted, a run and its video counted once."""
    keys = {f"r{r['id']}" for r in conn.execute(
        f"select r.id from run r join workflow w on w.id=r.workflow_id where w.name='make_video' and r.channel_id=? "
        f"and r.status in ({','.join('?' * len(ACTIVE_RUNS))})", (channel_id, *ACTIVE_RUNS))}
    for c in conn.execute(f"select id, run_id from content where channel_id=? and status in ({','.join('?' * len(WAITING))})",
                          (channel_id, *WAITING)):
        keys.add(f"r{c['run_id']}" if c["run_id"] else f"c{c['id']}")
    return len(keys)


def _sql_time(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")  # how run.created_at is written


def auto_starts(conn, channel_id: int, since: datetime) -> list[str]:
    """created_at of the runs this service started for the channel since `since`, newest first."""
    rows = conn.execute("select created_at, params_json from run where channel_id=? and created_at>=? order by created_at desc",
                        (channel_id, _sql_time(since))).fetchall()
    return [r["created_at"] for r in rows if json.loads(r["params_json"] or "{}").get("auto")]


class ProducerService:
    def __init__(self, conn, bus, store, runner):
        self.conn, self.bus, self.store, self.runner = conn, bus, store, runner

    async def tick(self, now: datetime) -> None:
        for cid in await review.expire(self.conn, self.runner, self.store, now):
            r = self.conn.execute("select status, channel_id from content where id=?", (cid,)).fetchone()
            self.bus.publish("content.updated", {"id": cid, "status": r["status"], "channel_id": r["channel_id"]})
        for ch in self.conn.execute("select id from channel where active=1 order by id").fetchall():
            try:
                await self._channel(ch["id"], now)
            except Exception:  # noqa: BLE001 - one channel's trouble must not stop the others
                log.exception("making a video for channel %s failed", ch["id"])

    async def _channel(self, channel_id: int, now: datetime) -> None:
        cfg = self.store.resolve(channel_id=channel_id).values
        cad = cfg.cadence
        if not cad.auto_produce or pending(self.conn, channel_id) >= wanted(cad):
            return
        tz = ZoneInfo(cad.timezone)
        midnight = now.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
        today = auto_starts(self.conn, channel_id, midnight)
        if len(today) >= math.ceil(cad.videos / cad.days) + 1:
            return
        if auto_starts(self.conn, channel_id, now - GAP):
            return
        if not budget.check(self.conn, cfg, channel_id, self.store.resolve().values):
            self.bus.publish("budget.blocked", {"channel_id": channel_id, "month": now.strftime("%Y-%m"), "what": "new videos"})
            return
        rid = await self.runner.start("make_video", channel_id, {"auto": True})
        log.info("channel %s: started video run %s", channel_id, rid)
