"""What a review does to a video: approve, reject, and what happens when nobody reviews it in time."""
import logging
from datetime import datetime, timedelta, timezone

from ..improve import state
from ..workflow.runner import InvalidTransition
from .calendar import schedule_ready

log = logging.getLogger("sma.review")
__all__ = ["InvalidTransition", "approve", "reject", "waiting_since", "expire"]


def _row(conn, cid: int):
    r = conn.execute("select * from content where id=?", (cid,)).fetchone()
    if not r:
        raise InvalidTransition("no such content")
    return r


def gate_of(conn, r) -> str | None:
    """The run's step that waits for this review, if any."""
    if not r["run_id"]:
        return None
    g = conn.execute("select step_id from step_run where run_id=? and status='waiting_approval' order by id desc",
                     (r["run_id"],)).fetchone()
    return g["step_id"] if g else None


TIMEOUT_NOTE = "not reviewed within"


async def approve(conn, runner, store, cid: int, now: datetime) -> None:
    """A video skipped only because nobody reviewed it in time can still be approved: it is finished, caption and all."""
    r = _row(conn, cid)
    if r["status"] == "rejected" and r["review_note"].startswith(TIMEOUT_NOTE):
        conn.execute("update content set status='ready', review_note='' where id=? and status='rejected'", (cid,))
        state.put(conn, f"produce_hold:{r['channel_id']}", "")  # the owner is back: making videos goes on
        schedule_ready(conn, store, now)
        return
    if r["status"] != "needs_review":
        raise InvalidTransition(f"this video is {r['status']}, not waiting for review")
    if step := gate_of(conn, r):
        await runner.approve(r["run_id"], step)
    conn.execute("update content set status='ready' where id=? and status='needs_review'", (cid,))
    schedule_ready(conn, store, now)


async def reject(conn, runner, cid: int, reason: str) -> None:
    r = _row(conn, cid)
    if r["status"] not in ("needs_review", "ready", "draft", "scheduled"):
        raise InvalidTransition(f"this video is {r['status']} and cannot be rejected")
    reason = reason or "rejected in review"
    if r["status"] == "scheduled":
        # Its posts are stopped first; one already on its way cannot be called back.
        if conn.execute("select count(*) n from post where content_id=? and status='publishing'", (cid,)).fetchone()["n"]:
            raise InvalidTransition("this video is being posted right now")
        conn.execute("update post set status='cancelled', error=? where content_id=? and status in "
                     "('scheduled','failed','needs_human')", (reason, cid))
    if step := gate_of(conn, r):
        await runner.reject(r["run_id"], step, reason)
    elif r["run_id"] and conn.execute("select 1 from run where id=? and status in ('queued','running','waiting_limit','waiting_approval')",
                                      (r["run_id"],)).fetchone():
        await runner.cancel(r["run_id"], error=f"rejected in review: {reason}")  # or it would finish it as ready
    conn.execute("update content set status='rejected', review_note=? where id=?", (reason, cid))


def _when(text: str | None) -> datetime | None:
    if not text:
        return None
    t = datetime.fromisoformat(text.replace(" ", "T"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)  # sqlite's current_timestamp is UTC without an offset


def waiting_since(conn, cid: int) -> datetime | None:
    """When the video began to wait: its run's gate, or else when the video was made."""
    r = _row(conn, cid)
    if r["run_id"]:
        g = conn.execute("select finished_at from step_run where run_id=? and status='waiting_approval' order by id desc",
                         (r["run_id"],)).fetchone()
        if g and g["finished_at"]:
            return _when(g["finished_at"])
    return _when(r["created_at"])


async def expire(conn, runner, store, now: datetime) -> list[int]:
    """Videos waiting longer than `autonomy.review_timeout_hours` are skipped or posted, as `review_timeout_action` says."""
    done = []
    for r in conn.execute("select id, channel_id from content where status='needs_review' order by id").fetchall():
        a = store.resolve(channel_id=r["channel_id"]).values.autonomy
        since = waiting_since(conn, r["id"])
        if since is None or now - since < timedelta(hours=a.review_timeout_hours):
            continue
        try:
            if a.review_timeout_action == "publish":
                await approve(conn, runner, store, r["id"], now)
            else:
                await reject(conn, runner, r["id"], f"{TIMEOUT_NOTE} {a.review_timeout_hours} h")
        except InvalidTransition as e:  # it changed meanwhile: the owner got there first
            log.info("content %s: %s", r["id"], e)
            continue
        except Exception:  # noqa: BLE001 - one broken video must not keep the others waiting forever
            log.exception("content %s: the review timeout failed", r["id"])
            continue
        done.append(r["id"])
    return done
