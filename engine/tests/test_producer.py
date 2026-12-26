import json
from datetime import datetime, timedelta, timezone

import pytest

from sma import paths
from sma.api.app import EngineState
from sma.config.schema import Cadence
from sma.notify import Notifier
from sma.publish import producer
from sma.publish.producer import ProducerService

from .test_content_api import content

# 15:00 in New York on the real day: content rows get the real time as created_at
NOW = datetime.now(timezone.utc).replace(hour=20, minute=0, second=0, microsecond=0)


class FakeRunner:
    def __init__(self, conn):
        self.conn, self.starts = conn, []

    async def start(self, name, channel_id, params=None):
        self.starts.append((name, channel_id, params))
        return run(self.conn, channel_id, "queued", NOW, params)

    async def approve(self, *a):
        pass

    async def reject(self, *a):
        pass

    async def cancel(self, *a, **k):
        pass


def run(conn, ch, status, at: datetime, params=None) -> int:
    wf = conn.execute("select id from workflow where name='make_video'").fetchone()
    wf = wf["id"] if wf else conn.execute("insert into workflow(name, version, yaml, is_current) values ('make_video',1,'',1)").lastrowid
    return conn.execute("insert into run(workflow_id, channel_id, status, params_json, created_at) values (?,?,?,?,?)",
                        (wf, ch, status, json.dumps(params or {}),
                         at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"))).lastrowid


def channel(conn) -> int:
    p = conn.execute("insert or ignore into platform(key, name) values ('tiktok','TikTok')").lastrowid
    p = conn.execute("select id from platform where key='tiktok'").fetchone()["id"]
    a = conn.execute("insert into account(platform_id, handle) values (?, 'why')", (p,)).lastrowid
    return conn.execute("insert into channel(account_id, name) values (?, 'Why?')", (a,)).lastrowid


@pytest.fixture
def state():
    s = EngineState.open(paths.home())
    yield s
    s.conn.close()


@pytest.fixture
def svc(state):
    return ProducerService(state.conn, state.bus, state.store, FakeRunner(state.conn))


def test_wanted():
    assert producer.wanted(Cadence(videos=1, days=1, lead_days=2)) == 2
    assert producer.wanted(Cadence(videos=1, days=3, lead_days=1)) == 1
    assert producer.wanted(Cadence(videos=3, days=1, lead_days=1)) == 3
    assert producer.wanted(Cadence(videos=0)) == 0


async def test_starts_when_buffer_short(state, svc):
    ch = channel(state.conn)
    await svc.tick(NOW)
    assert svc.runner.starts == [("make_video", ch, {"auto": True})]


async def test_one_start_per_tick(state, svc):
    channel(state.conn)
    await svc.tick(NOW)
    assert len(svc.runner.starts) == 1


async def test_stops_when_buffer_full(state, svc):
    ch = channel(state.conn)
    content(state.conn, ch, status="needs_review")
    run(state.conn, ch, "running", NOW - timedelta(hours=3))
    await svc.tick(NOW)
    assert svc.runner.starts == []


def test_run_and_its_content_count_once(state):
    ch = channel(state.conn)
    rid = run(state.conn, ch, "waiting_approval", NOW)
    content(state.conn, ch, rid, status="needs_review")
    content(state.conn, ch, status="scheduled")
    content(state.conn, ch, status="published")
    run(state.conn, ch, "failed", NOW)
    assert producer.pending(state.conn, ch) == 2


async def test_daily_cap(state, svc):
    ch = channel(state.conn)
    run(state.conn, ch, "failed", NOW - timedelta(hours=4), {"auto": True})
    run(state.conn, ch, "failed", NOW - timedelta(hours=2), {"auto": True})
    await svc.tick(NOW)
    assert svc.runner.starts == []
    await svc.tick(NOW + timedelta(hours=10))  # 01:00 the next day in New York
    assert len(svc.runner.starts) == 1


async def test_gap_between_starts(state, svc):
    ch = channel(state.conn)
    rid = run(state.conn, ch, "failed", NOW - timedelta(minutes=30), {"auto": True})
    await svc.tick(NOW)
    assert svc.runner.starts == []
    state.conn.execute("update run set created_at=? where id=?",
                       ((NOW - timedelta(minutes=61)).strftime("%Y-%m-%d %H:%M:%S"), rid))
    await svc.tick(NOW)
    assert len(svc.runner.starts) == 1


async def test_skips_paused_off_and_zero(state, svc):
    a = channel(state.conn)
    state.conn.execute("update channel set active=0 where id=?", (a,))
    b = channel(state.conn)
    state.store.set("channel", b, "cadence.auto_produce", False)
    c = channel(state.conn)
    state.store.set("channel", c, "cadence.videos", 0)
    await svc.tick(NOW)
    assert svc.runner.starts == []


async def test_budget_blocked_event_once(state, svc):
    ch = channel(state.conn)
    state.store.set("global", None, "budget.monthly_cap_usd", 1.0)
    state.conn.execute("insert into cost_entry(channel_id, provider, units, usd, ts) values (?, 'claude', 1, 5, ?)",
                       (ch, datetime.now(timezone.utc).isoformat()))  # the budget counts this month
    seen = []
    orig = state.bus.publish
    state.bus.publish = lambda t, p: (seen.append((t, p)), orig(t, p))[1]
    await svc.tick(NOW)
    await svc.tick(NOW + timedelta(minutes=1))
    assert svc.runner.starts == []
    blocked = [p for t, p in seen if t == "budget.blocked"]
    assert blocked and blocked[0]["what"] == "new videos" and blocked[0]["month"] == NOW.strftime("%Y-%m")
    n = Notifier(state.conn, state.store, [])
    told = [n._meaning("budget.blocked", p) for p in blocked]
    assert told[0] is not None and all(t is None for t in told[1:])


async def test_tick_runs_review_expire(state, svc):
    ch = channel(state.conn)
    cid = content(state.conn, ch, status="needs_review")
    state.conn.execute("update content set created_at=? where id=?",
                       ((NOW - timedelta(hours=25)).strftime("%Y-%m-%d %H:%M:%S"), cid))
    await svc.tick(NOW)
    assert state.conn.execute("select status from content where id=?", (cid,)).fetchone()["status"] == "rejected"


def _expired(state, ch):
    cid = content(state.conn, ch, status="needs_review")
    state.conn.execute("update content set created_at=? where id=?",
                       ((NOW - timedelta(hours=25)).strftime("%Y-%m-%d %H:%M:%S"), cid))
    return cid


async def test_skip_by_timeout_holds_production_until_a_video_is_started_by_hand(state, svc):
    ch = channel(state.conn)
    seen = []
    orig = state.bus.publish
    state.bus.publish = lambda t, p: (seen.append((t, p)), orig(t, p))[1]
    cid = _expired(state, ch)
    await svc.tick(NOW)
    await svc.tick(NOW + timedelta(hours=3))
    assert svc.runner.starts == []  # nobody reviews: nothing more is made
    told = [p for t, p in seen if t == "content.expired"]
    assert told == [{"id": cid, "channel_id": ch, "action": "skip"}]
    n = Notifier(state.conn, state.store, [])
    assert "start one" in n._meaning("content.expired", told[0])[1]
    run(state.conn, ch, "running", NOW + timedelta(hours=4))  # the owner starts one in the Studio
    state.conn.execute("update run set status='succeeded'")
    await svc.tick(NOW + timedelta(hours=5))
    assert len(svc.runner.starts) == 1


async def test_budget_blocked_published_once_per_month(state, svc):
    ch = channel(state.conn)
    state.store.set("global", None, "budget.monthly_cap_usd", 1.0)
    state.conn.execute("insert into cost_entry(channel_id, provider, units, usd, ts) values (?, 'claude', 1, 5, ?)",
                       (ch, datetime.now(timezone.utc).isoformat()))
    seen = []
    orig = state.bus.publish
    state.bus.publish = lambda t, p: (seen.append(t), orig(t, p))[1]
    for k in range(4):
        await svc.tick(NOW + timedelta(minutes=k))
    assert seen.count("budget.blocked") == 1


async def test_one_bad_video_does_not_stop_the_tick(state, svc, monkeypatch):
    from sma.publish import review
    ch = channel(state.conn)

    async def broken(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(review, "expire", broken)
    await svc.tick(NOW)
    assert svc.runner.starts == [("make_video", ch, {"auto": True})]
