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


def a_comment(conn, status="drafted", text="Thanks!"):
    row = conn.execute("select id from platform where key='youtube'").fetchone()
    y = row[0] if row else conn.execute("insert into platform(key, name) values ('youtube','YouTube')").lastrowid
    a = conn.execute("insert into account(platform_id, handle) values (?, 'Why?')", (y,)).lastrowid
    return conn.execute("insert into comment(account_id, platform_comment_id, platform_post_id, author_name, text, status, "
                        "reply_text) values (?, ?, 'v1', 'Fan', 'Why is ice slippery?', ?, ?)", (a, f"c{a}", status, text)).lastrowid


async def test_inbox_edit_send_and_skip(client, state):
    cid = a_comment(state.conn)
    [c] = (await client.get("/comments", params={"status": "drafted"})).json()
    assert c["id"] == cid and c["text"] == "Why is ice slippery?" and c["reply_text"] == "Thanks!"
    r = await client.patch(f"/comments/{cid}", json={"reply_text": "Because a thin layer of water forms."})
    assert r.json()["reply_text"] == "Because a thin layer of water forms."
    assert (await client.patch(f"/comments/{cid}", json={"reply_text": "see https://x.example"})).status_code == 422
    r = await client.post(f"/comments/{cid}/send")
    assert r.json()["status"] == "approved" and r.json()["send_after"]
    assert (await client.post(f"/comments/{cid}/skip")).status_code == 409  # already on its way


async def test_skip_a_draft(client, state):
    cid = a_comment(state.conn)
    assert (await client.post(f"/comments/{cid}/skip")).json()["status"] == "skipped"
    assert (await client.post(f"/comments/{cid}/send")).json()["status"] == "approved"  # a person may change their mind
    empty = a_comment(state.conn, status="skipped", text="")  # skipped by the agent, no draft
    assert (await client.post(f"/comments/{empty}/send")).status_code == 422
    assert (await client.get("/comments/999")).status_code == 404


async def test_the_drafter_records_its_cost_and_skips_a_broken_answer(state, monkeypatch):
    from sma.agents import claude_cli
    from sma.insights.drafter import ClaudeDrafter
    ch_acc = state.conn.execute("insert into platform(key, name) values ('youtube','YouTube')").lastrowid
    acc = state.conn.execute("insert into account(platform_id, handle) values (?, 'x')", (ch_acc,)).lastrowid
    ch = state.conn.execute("insert into channel(account_id, name) values (?, 'Why?')", (acc,)).lastrowid
    answers = iter([{"action": "reply", "text": "Hi!"}, {"action": "dance"}])

    class FakeSession:
        def __init__(self, hub, prompt, cwd, model, tools, **k):
            assert tools == [] and k["schema"]["required"] == ["action", "text"]

        async def run(self, ctx=None):
            return claude_cli.AgentResult("", False, 0.002, "s", "t1", next(answers))

    monkeypatch.setattr("sma.insights.drafter.ClaudeSession", FakeSession)
    monkeypatch.setattr("sma.insights.drafter.TerminalHub.instance", object())
    d = ClaudeDrafter(state.conn, state.store)
    assert await d.draft("prompt", ch) == {"action": "reply", "text": "Hi!"}
    assert (await d.draft("prompt", ch))["action"] == "skip"
    assert state.conn.execute("select round(sum(usd), 4) from cost_entry where channel_id=?", (ch,)).fetchone()[0] == 0.004


async def test_a_comment_by_your_own_account_cannot_be_sent(client, state):
    cid = a_comment(state.conn, status="skipped", text="Hi")
    state.conn.execute("update comment set error='written by one of your own accounts' where id=?", (cid,))
    assert (await client.post(f"/comments/{cid}/send")).status_code == 409
    assert (await client.patch(f"/comments/{cid}", json={"reply_text": "Hello"})).status_code == 409


async def test_a_reply_that_may_be_online_cannot_be_resent(client, state):
    cid = a_comment(state.conn, status="unknown")
    assert (await client.post(f"/comments/{cid}/send")).status_code == 409
    assert (await client.post(f"/comments/{cid}/skip")).json()["status"] == "skipped"  # a person checked it


async def test_list_limits_are_clamped(client, state):
    assert (await client.get("/comments", params={"limit": 10**9})).status_code == 422
    assert (await client.get("/metrics/posts", params={"limit": 0})).status_code == 422
