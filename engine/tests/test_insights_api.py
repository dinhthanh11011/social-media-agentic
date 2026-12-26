from datetime import datetime, timedelta, timezone

import httpx
import pytest

from sma import paths
from sma.api.app import EngineState, create_app

H = {"Authorization": "Bearer test-token"}


@pytest.fixture
def state():
    s = EngineState.open(paths.home())
    yield s
    s.conn.close()


@pytest.fixture
async def client(state):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(state)), base_url="http://t", headers=H) as c:
        yield c


def world(conn):
    now = datetime.now(timezone.utc)
    t = conn.execute("insert into platform(key, name) values ('tiktok','TikTok')").lastrowid
    y = conn.execute("insert into platform(key, name) values ('youtube','YouTube')").lastrowid
    a = conn.execute("insert into account(platform_id, handle) values (?, 'why.daily.science')", (t,)).lastrowid
    b = conn.execute("insert into account(platform_id, handle) values (?, 'Why? (YouTube)')", (y,)).lastrowid
    ch = conn.execute("insert into channel(account_id, name, also_post_to_json) values (?, 'Why?', ?)", (a, f"[{b}]")).lastrowid
    for acc, old, new in ((a, 10, 25), (b, 3, 5)):
        conn.execute("insert into metric_snapshot(account_id, milestone, ts, followers) values (?,?,?,?)",
                     (acc, "day:old", (now - timedelta(days=8)).isoformat(), old))
        conn.execute("insert into metric_snapshot(account_id, milestone, ts, followers) values (?,?,?,?)",
                     (acc, "day:new", now.isoformat(), new))
    cid = conn.execute("insert into content(channel_id, title, status) values (?, 'Why is ice slippery?', 'published')",
                       (ch,)).lastrowid
    pid = conn.execute("insert into post(content_id, account_id, status, posted_at, platform_post_id, url) "
                       "values (?,?, 'published', ?, 'v1', 'https://t/1')", (cid, a, now.isoformat())).lastrowid
    for m, views, age in (("24h", 100, 24.0), ("72h", 300, 75.5)):
        conn.execute("insert into metric_snapshot(post_id, account_id, channel_id, milestone, age_hours, ts, views, likes, comments) "
                     "values (?,?,?,?,?,?,?,?,?)", (pid, a, ch, m, age, now.isoformat(), views, 9, 1))
    conn.execute("insert into cost_entry(channel_id, provider, usd) values (?, 'claude', 1.5)", (ch,))
    wf = conn.execute("select id from workflow limit 1").fetchone()
    if wf:
        conn.execute("insert into run(workflow_id, channel_id, status) values (?,?, 'running')", (wf["id"], ch))
    return ch, a, pid, bool(wf)


async def test_summary_per_channel(client, state):
    ch, _, _, has_wf = world(state.conn)
    [s] = (await client.get("/metrics/summary")).json()
    assert s["channel_id"] == ch and s["name"] == "Why?"
    assert s["followers"] == 30 and s["followers_change_7d"] == 17  # both accounts of the channel
    assert s["views_month"] == 300  # the newest figure of each video, not the sum of its snapshots
    assert s["cost_month_usd"] == 1.5 and s["videos_running"] == (1 if has_wf else 0)


async def test_posts_with_latest_snapshot_per_milestone(client, state):
    ch, a, pid, _ = world(state.conn)
    [p] = (await client.get("/metrics/posts", params={"channel_id": ch})).json()
    assert p["post_id"] == pid and p["title"] == "Why is ice slippery?" and p["platform"] == "tiktok"
    assert p["handle"] == "why.daily.science" and p["url"] == "https://t/1"
    assert p["snapshots"]["72h"]["views"] == 300 and p["snapshots"]["72h"]["age_hours"] == 75.5  # late: its real age
    assert set(p["snapshots"]) == {"24h", "72h"}


async def test_account_series(client, state):
    _, a, _, _ = world(state.conn)
    got = (await client.get(f"/metrics/accounts/{a}/series", params={"days": 30})).json()
    assert [x["followers"] for x in got] == [10, 25] and all("ts" in x for x in got)
    assert (await client.get("/metrics/accounts/999/series")).status_code == 404
