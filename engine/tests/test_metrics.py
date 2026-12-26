from datetime import datetime, timedelta, timezone

import pytest

from sma.config.store import ConfigStore
from sma.events import EventBus
from sma.insights.metrics import MetricsService, due_milestones
from sma.publish.base import AccountMetrics, LoginExpired, Metrics
from sma.workflow.errors import RetryLater

T0 = datetime(2027, 3, 1, 12, 0, tzinfo=timezone.utc)


class Reader:
    key = "tiktok"

    def __init__(self, fail=None):
        self.post_calls, self.account_calls, self.fail = [], [], fail

    async def post_metrics(self, account_id, ids):
        self.post_calls.append(sorted(ids))
        if self.fail:
            raise self.fail
        return {i: Metrics(views=100, likes=5, comments=1, shares=2) for i in ids}

    async def account_metrics(self, account_id):
        self.account_calls.append(account_id)
        if self.fail:
            raise self.fail
        return AccountMetrics(followers=42)


class NoReads:
    key = "tiktok"


@pytest.fixture
def world(conn):
    p = conn.execute("insert into platform(key, name) values ('tiktok','TikTok')").lastrowid
    a = conn.execute("insert into account(platform_id, handle) values (?, 'why')", (p,)).lastrowid
    ch = conn.execute("insert into channel(account_id, name) values (?, 'Why?')", (a,)).lastrowid
    pids = []
    for i in range(2):
        cid = conn.execute("insert into content(channel_id, title, status) values (?, 't', 'published')", (ch,)).lastrowid
        pids.append(conn.execute("insert into post(content_id, account_id, status, posted_at, platform_post_id, adapter) "
                                 "values (?,?, 'published', ?, ?, 'tiktok')", (cid, a, T0.isoformat(), f"v{i}")).lastrowid)
    return conn, a, pids


def service(conn, adapter):
    return MetricsService(conn, EventBus(conn), ConfigStore(conn), {"tiktok": adapter})


def rows(conn, where="post_id is not null"):
    return [dict(r) for r in conn.execute(f"select * from metric_snapshot where {where} order by id")]


def test_milestones_due():
    assert due_milestones(T0, set(), T0 + timedelta(minutes=30)) == []
    assert due_milestones(T0, set(), T0 + timedelta(hours=1.2)) == ["1h"]
    assert due_milestones(T0, {"1h"}, T0 + timedelta(hours=25)) == ["24h"]
    assert due_milestones(T0, {"1h", "24h"}, T0 + timedelta(hours=25)) == []
    assert due_milestones(T0, {"1h", "24h", "72h", "7d"}, T0 + timedelta(days=30)) == []


async def test_each_milestone_once(world):
    conn, a, pids = world
    r = Reader()
    s = service(conn, r)
    await s.tick(T0 + timedelta(hours=1, minutes=5))
    await s.tick(T0 + timedelta(hours=1, minutes=6))
    got = rows(conn)
    assert [(x["post_id"], x["milestone"]) for x in got] == [(pids[0], "1h"), (pids[1], "1h")]
    assert r.post_calls == [["v0", "v1"]]  # one batched call for the account
    assert got[0]["views"] == 100 and got[0]["account_id"] == a and got[0]["channel_id"]


async def test_late_snapshot_keeps_its_real_age(world):
    conn, _, pids = world
    await service(conn, Reader()).tick(T0 + timedelta(hours=74))  # the engine was off for three days
    got = [x for x in rows(conn) if x["post_id"] == pids[0]]
    assert [x["milestone"] for x in got] == ["72h"] and got[0]["age_hours"] == pytest.approx(74)


async def test_one_account_snapshot_per_day_in_the_account_timezone(world):
    conn, a, _ = world
    r = Reader()
    s = service(conn, r)
    # 2027-03-01 23:30 and 23:50 in New York (the default cadence timezone) are one day; 00:10 is the next
    for t in ("2027-03-02T04:30:00+00:00", "2027-03-02T04:50:00+00:00", "2027-03-02T05:10:00+00:00"):
        await s.tick(datetime.fromisoformat(t))
    got = rows(conn, "post_id is null")
    assert [x["milestone"] for x in got] == ["day:2027-03-01", "day:2027-03-02"] and got[0]["followers"] == 42
    assert r.account_calls == [a, a]


async def test_adapter_without_metrics_is_skipped(world):
    conn, _, _ = world
    await service(conn, NoReads()).tick(T0 + timedelta(hours=2))
    assert rows(conn, "1=1") == []


async def test_quota_error_skips_the_account(world):
    conn, a, _ = world
    r = Reader(fail=RetryLater(T0 + timedelta(hours=10), "quota"))
    s = service(conn, r)
    await s.tick(T0 + timedelta(hours=2))
    await s.tick(T0 + timedelta(hours=3))  # still before retry_at: the account is not asked again
    assert rows(conn, "1=1") == [] and len(r.post_calls) == 1
    r.fail = None
    await s.tick(T0 + timedelta(hours=11))
    assert len(rows(conn)) == 2


async def test_expired_login_marks_the_account(world):
    conn, a, _ = world
    await service(conn, Reader(fail=LoginExpired("gone"))).tick(T0 + timedelta(hours=2))
    assert conn.execute("select health from account where id=?", (a,)).fetchone()[0] == "login_expired"


async def test_a_missing_permission_marks_the_account(world):
    from sma.publish.base import NeedsScope
    conn, a, _ = world
    await service(conn, Reader(fail=NeedsScope("sign in again"))).tick(T0 + timedelta(hours=2))
    assert conn.execute("select health from account where id=?", (a,)).fetchone()[0] == "needs_scope"


async def test_the_account_id_on_the_platform_is_kept(world):
    conn, a, _ = world

    class WithId(Reader):
        async def account_metrics(self, account_id):
            return AccountMetrics(followers=1, user_id="UCwhy")

    await service(conn, WithId()).tick(T0 + timedelta(hours=2))
    assert conn.execute("select platform_user_id from account where id=?", (a,)).fetchone()[0] == "UCwhy"


async def test_a_failing_read_is_not_repeated_every_tick(world):
    conn, _, _ = world
    r = Reader(fail=RuntimeError("YouTube answered 500"))
    s = service(conn, r)
    await s.tick(T0 + timedelta(hours=2))
    await s.tick(T0 + timedelta(hours=2, seconds=15))
    assert len(r.post_calls) == 1


async def test_a_post_without_numbers_is_asked_again_only_hourly(world):
    conn, _, pids = world

    class Nothing(Reader):
        async def post_metrics(self, account_id, ids):
            self.post_calls.append(sorted(ids))
            return {}  # a TikTok inbox draft, or a deleted video

    r = Nothing()
    s = service(conn, r)
    await s.tick(T0 + timedelta(hours=2))
    await s.tick(T0 + timedelta(hours=2, seconds=15))
    assert len(r.post_calls) == 1
    await s.tick(T0 + timedelta(hours=3, seconds=1))
    assert len(r.post_calls) == 2


async def test_a_post_without_numbers_leaves_the_list_after_a_week(world):
    conn, _, pids = world

    class Nothing(Reader):
        async def post_metrics(self, account_id, ids):
            self.post_calls.append(sorted(ids))
            return {}

    r = Nothing()
    await service(conn, r).tick(T0 + timedelta(days=8))
    got = rows(conn)
    assert {(x["milestone"], x["views"]) for x in got} == {("7d", None)}
    await service(conn, r).tick(T0 + timedelta(days=9))
    assert len(r.post_calls) == 1
