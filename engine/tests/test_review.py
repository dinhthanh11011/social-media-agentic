from datetime import datetime, timedelta, timezone

import pytest

from sma import paths
from sma.api.app import EngineState
from sma.publish import review
from sma.workflow import steps

from .test_content_api import REVIEWED, channel, content, wait_step

NOW = datetime.now(timezone.utc)


@pytest.fixture
def state():
    s = EngineState.open(paths.home())
    yield s
    s.conn.close()


async def waiting(state, hours: float, ch=None):
    """A video whose run has waited `hours` for review."""
    state.workflows.save(REVIEWED, set(steps.registry()))
    ch = ch or channel(state.conn)
    rid = await state.runner.start("reviewed", ch)
    await wait_step(state.conn, rid, "caption_post", "waiting_approval")
    state.conn.execute("update step_run set finished_at=? where run_id=? and step_id='caption_post'",
                       ((NOW - timedelta(hours=hours)).isoformat(), rid))
    return content(state.conn, ch, rid), rid


async def test_expire_skips_after_timeout(state):
    cid, rid = await waiting(state, 25)
    assert await review.expire(state.conn, state.runner, state.store, NOW) == [cid]
    r = state.conn.execute("select status, review_note from content where id=?", (cid,)).fetchone()
    assert (r["status"], r["review_note"]) == ("rejected", "not reviewed within 24 h")
    await state.runner.wait_idle()
    assert state.conn.execute("select status from run where id=?", (rid,)).fetchone()["status"] in ("cancelled", "failed")


async def test_expire_publish_action_approves(state):
    state.store.set("global", None, "autonomy.review_timeout_action", "publish")
    cid, rid = await waiting(state, 25)
    assert await review.expire(state.conn, state.runner, state.store, NOW) == [cid]
    assert state.conn.execute("select status from content where id=?", (cid,)).fetchone()["status"] == "scheduled"
    assert state.conn.execute("select count(*) n from post where content_id=?", (cid,)).fetchone()["n"] == 1


async def test_expire_leaves_fresh_videos(state):
    cid, _ = await waiting(state, 2)
    assert await review.expire(state.conn, state.runner, state.store, NOW) == []
    assert state.conn.execute("select status from content where id=?", (cid,)).fetchone()["status"] == "needs_review"


async def test_expire_per_channel_timeout(state):
    ch = channel(state.conn)
    state.store.set("channel", ch, "autonomy.review_timeout_hours", 1)
    cid, _ = await waiting(state, 2, ch)
    assert await review.expire(state.conn, state.runner, state.store, NOW) == [cid]


def test_waiting_since_falls_back_to_created_at(state):
    cid = content(state.conn, channel(state.conn))
    assert review.waiting_since(state.conn, cid) is not None


async def test_approve_and_reject_refuse_wrong_status(state):
    cid = content(state.conn, channel(state.conn), status="published")
    with pytest.raises(review.InvalidTransition):
        await review.approve(state.conn, state.runner, state.store, cid, NOW)
    with pytest.raises(review.InvalidTransition):
        await review.reject(state.conn, state.runner, cid, "no")


async def test_expire_survives_one_broken_video(state, monkeypatch):
    a, _ = await waiting(state, 25)
    b = content(state.conn, state.conn.execute("select channel_id from content where id=?", (a,)).fetchone()[0])
    state.conn.execute("update content set created_at='2000-01-01 00:00:00' where id=?", (b,))
    real = review.reject

    async def flaky(conn, runner, cid, reason):
        if cid == a:
            raise RuntimeError("boom")
        return await real(conn, runner, cid, reason)
    monkeypatch.setattr(review, "reject", flaky)
    assert await review.expire(state.conn, state.runner, state.store, NOW) == [b]


async def test_a_video_skipped_by_the_timeout_can_still_be_approved(state):
    from sma.improve import state as kv
    cid, _ = await waiting(state, 25)
    await review.expire(state.conn, state.runner, state.store, NOW)
    ch = state.conn.execute("select channel_id from content where id=?", (cid,)).fetchone()[0]
    kv.put(state.conn, f"produce_hold:{ch}", "2026-01-01 00:00:00")
    await review.approve(state.conn, state.runner, state.store, cid, NOW)
    assert state.conn.execute("select status from content where id=?", (cid,)).fetchone()["status"] == "scheduled"
    assert not kv.get(state.conn, f"produce_hold:{ch}")  # the owner is back: production goes on


async def test_a_video_rejected_by_hand_stays_rejected(state):
    cid, _ = await waiting(state, 1)
    await review.reject(state.conn, state.runner, cid, "off topic")
    with pytest.raises(review.InvalidTransition):
        await review.approve(state.conn, state.runner, state.store, cid, NOW)
