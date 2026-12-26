"""Apply an approved skill or code proposal: merge it into main, restart, and keep it only if the engine comes back.

The boot wrapper (scripts/engine-boot.sh) counts the starts after a merge and resets to the old commit when the engine keeps
failing; UpgradeWatch, a scheduler service, then tells what happened, or confirms the change after a good tick."""
import asyncio
import json
import logging
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .. import paths
from .gitops import Repo, forbidden

log = logging.getLogger(__name__)
MARK = "upgrade.json"


class Busy(Exception):
    pass


class NotReady(Exception):
    pass


class Dirty(Exception):
    pass


def busy(conn) -> str | None:
    """What would be cut off by a restart now, or None."""
    n = conn.execute("select (select count(*) from run where status in ('queued','running')), "
                     "(select count(*) from post where status='publishing'), "
                     "(select count(*) from comment where status='sending')").fetchone()
    parts = [f"{n[0]} run(s) working", f"{n[1]} post(s) uploading", f"{n[2]} repl(ies) sending"]
    return ", ".join(p for p, k in zip(parts, n) if k) or None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _publish(conn, bus, pid: int) -> None:
    r = conn.execute("select id, kind, title, status, error from proposal where id=?", (pid,)).fetchone()
    if r:
        bus.publish("proposal.updated", dict(r))


_LOCK = asyncio.Lock()


async def apply(conn, bus, repo: Repo, home: Path, pid: int, exit=os._exit, delay: float = 1.0, building: bool = False) -> None:
    if _LOCK.locked() or (Path(home) / MARK).exists() or conn.execute(
            "select 1 from proposal where status='applying'").fetchone():
        raise Busy("an approved change is restarting the engine right now; try again in a minute")
    if building:
        raise Busy("another proposal is being built; apply when it is done")
    async with _LOCK:
        await _apply(conn, bus, repo, home, pid, exit, delay)


async def _apply(conn, bus, repo: Repo, home: Path, pid: int, exit, delay: float) -> None:
    r = conn.execute("select * from proposal where id=?", (pid,)).fetchone()
    if r is None or r["kind"] not in ("skill", "code") or r["status"] != "ready" or not r["branch"]:
        raise NotReady(f"proposal {pid} is not a built skill or code change waiting to be applied")
    if not os.environ.get("SMA_BOOT"):
        raise NotReady("the engine was not started through scripts/engine-boot.sh, so it could not go back by itself: "
                       "run scripts/launchagent.sh install once, then apply")
    if why := busy(conn):
        raise Busy(f"not now: {why}. Try again when they are done")
    if await repo.branch() != "main" or not await repo.clean():
        raise Dirty("the app's folder has changes of its own or is not on main: it must be clean before a merge")
    base = await repo.head()
    if bad := forbidden(await repo.changed(base, r["branch"])):
        raise NotReady("it changes files a rollback cannot undo: " + ", ".join(bad))
    if not await repo.merges_cleanly(r["branch"]):
        raise NotReady("it conflicts with changes made since it was built: build it again")
    db = paths.db_path()
    with sqlite3.connect(db.parent / f"app.db.before-p{pid}") as dest:
        conn.backup(dest)
    merged = await repo.merge(r["branch"], f"Apply proposal {pid}: {r['title']}"[:120])
    (Path(home) / MARK).write_text(json.dumps({"proposal": pid, "base": base, "merged": merged, "attempts": 0}))
    conn.execute("update proposal set status='applying', merged_commit=?, base_commit=?, updated_at=? where id=?",
                 (merged, base, _now(), pid))
    _publish(conn, bus, pid)
    log.info("proposal %s merged as %s; restarting", pid, merged[:7])
    asyncio.get_running_loop().call_later(delay, exit, 0)  # launchd starts the engine again, through engine-boot.sh


def recover(conn, home: Path) -> None:
    """At start: a build cut off by a restart failed; an apply whose restart never came (no mark) failed too."""
    now = _now()
    conn.execute("update proposal set status='failed', error='the engine restarted while it was being built: build it again', "
                 "updated_at=? where status='building'", (now,))
    if not (Path(home) / MARK).exists():
        conn.execute("update proposal set status='failed', error='the engine restarted before this change was confirmed: "
                     "check it and apply again', updated_at=? where status='applying'", (now,))


class UpgradeWatch:
    """Acts on the mark after the first full scheduler tick: by then the engine has started and worked once."""
    def __init__(self, conn, bus, repo: Repo, home: Path):
        self.conn, self.bus, self.repo, self.home = conn, bus, repo, Path(home)
        self.ticks = 0

    async def tick(self, now) -> None:
        self.ticks += 1
        mark = self.home / MARK
        if self.ticks < 2 or not mark.exists():
            return
        try:
            m = json.loads(mark.read_text())
        except ValueError:
            mark.unlink(missing_ok=True)
            return
        pid = m.get("proposal")
        if m.get("rolled_back"):
            self.conn.execute("update proposal set status='rolled_back', error=?, updated_at=? where id=?",
                              (f"the engine did not start with this change; went back to {str(m.get('base'))[:7]}", _now(), pid))
        else:
            self.conn.execute("update proposal set status='applied', applied_at=?, error=null, updated_at=? where id=?",
                              (_now(), _now(), pid))
            wt = self.home / "worktrees" / f"p{pid}"
            if wt.exists():
                await self.repo.git("worktree", "remove", "--force", str(wt), check=False)
        mark.unlink(missing_ok=True)
        _publish(self.conn, self.bus, pid)
