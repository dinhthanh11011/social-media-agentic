import asyncio
import json

import httpx
import pytest

from sma import paths
from sma.api.app import EngineState, create_app
from sma.workflow import steps

H = {"Authorization": "Bearer test-token"}


@steps.step_type("test.write")
async def _write(ctx):
    with (ctx.run_dir / "feedback").open("a") as f:
        f.write("|".join(ctx.feedback) + "\n")
    return {}


REVIEWED = """name: reviewed
steps:
  - {id: script, type: test.write}
  - {id: storyboard, type: demo.sleep, needs: [script], params: {seconds: 0, ticks: 1}}
  - {id: caption_post, type: demo.sleep, needs: [storyboard], gate: true, params: {seconds: 0, ticks: 1}}
"""


@pytest.fixture
def state():
    s = EngineState.open(paths.home())
    yield s
    s.conn.close()


@pytest.fixture
async def client(state):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(state)), base_url="http://t",
                                 headers=H) as c:
        yield c


def channel(conn) -> int:
    p = conn.execute("insert into platform(key, name) values ('tiktok','TikTok')").lastrowid
    a = conn.execute("insert into account(platform_id, handle) values (?, 'why')", (p,)).lastrowid
    return conn.execute("insert into channel(account_id, name) values (?, 'Why?')", (a,)).lastrowid


def content(conn, ch, run_id=None, status="needs_review") -> int:
    return conn.execute(
        "insert into content(channel_id, run_id, title, caption, hashtags_json, credits_json, status, qc_score, "
        "qc_issues_json, videos_json) values (?,?,?,?,?,?,?,?,?,?)",
        (ch, run_id, "Why is ice slippery?", "Body", json.dumps(["#science"]),
         json.dumps(["Music: Calm by A (CC BY)", "Photo: B / Pexels"]), status, 7.5,
         json.dumps([{"scene": 2, "problem": "small text", "fix": "bigger"}]), json.dumps({"9x16": "/v.mp4"}))).lastrowid


async def wait_step(conn, run_id, step, status, timeout=5.0):
    end = asyncio.get_running_loop().time() + timeout
    while True:
        r = conn.execute("select status from step_run where run_id=? and step_id=?", (run_id, step)).fetchone()
        if r and r["status"] == status:
            return
        if asyncio.get_running_loop().time() > end:
            raise AssertionError(f"{step} is {r and r['status']}, not {status}")
        await asyncio.sleep(0.01)


async def test_content_list_and_detail(client, state):
    cid = content(state.conn, channel(state.conn))
    assert [c["id"] for c in (await client.get("/content", params={"status": "needs_review"})).json()] == [cid]
    assert (await client.get("/content", params={"status": "ready"})).json() == []
    d = (await client.get(f"/content/{cid}")).json()
    assert d["videos"] == {"9x16": "/v.mp4"} and d["qc_score"] == 7.5 and d["qc_issues"][0]["scene"] == 2
    assert d["hashtags"] == ["#science"]
    assert (await client.get("/content/999")).status_code == 404


async def test_edit_caption_keeps_credits(client, state):
    cid = content(state.conn, channel(state.conn))
    r = await client.patch(f"/content/{cid}", json={"caption": "A new body", "hashtags": ["#ice"], "title": "Ice!"})
    assert r.status_code == 200
    d = (await client.get(f"/content/{cid}")).json()
    assert d["caption"] == "A new body" and d["title"] == "Ice!" and d["hashtags"] == ["#ice"]
    assert d["credits"] == ["Music: Calm by A (CC BY)", "Photo: B / Pexels"]
    assert d["post_text"].startswith("A new body") and d["post_text"].endswith("Music: Calm by A (CC BY)\nPhoto: B / Pexels")
    r = await client.patch(f"/content/{cid}", json={"credits": []})  # credits are not editable
    assert r.status_code == 422


async def test_reject_never_reaches_the_calendar(client, state):
    cid = content(state.conn, channel(state.conn))
    assert (await client.post(f"/content/{cid}/reject", json={"reason": "off topic"})).status_code == 200
    assert (await client.get(f"/content/{cid}")).json()["status"] == "rejected"
    assert (await client.post(f"/content/{cid}/approve")).status_code == 409
    assert state.conn.execute("select count(*) n from post").fetchone()["n"] == 0


async def test_approve_releases_the_gate(client, state):
    state.workflows.save(REVIEWED, set(steps.registry()))
    rid = await state.runner.start("reviewed", None)
    await wait_step(state.conn, rid, "caption_post", "waiting_approval")
    cid = content(state.conn, channel(state.conn), rid)
    assert (await client.post(f"/content/{cid}/approve")).status_code == 200
    await wait_step(state.conn, rid, "caption_post", "succeeded")
    d = (await client.get(f"/content/{cid}")).json()
    assert d["status"] == "scheduled" and len(d["posts"]) == 1 and d["posts"][0]["status"] == "scheduled"


async def test_redo_passes_the_note_to_the_step(client, state):
    state.workflows.save(REVIEWED, set(steps.registry()))
    rid = await state.runner.start("reviewed", None)
    await wait_step(state.conn, rid, "caption_post", "waiting_approval")
    cid = content(state.conn, channel(state.conn), rid)
    r = await client.post(f"/content/{cid}/redo", json={"from": "script", "note": "Open with the question."})
    assert r.status_code == 200
    await asyncio.sleep(0.05)
    await wait_step(state.conn, rid, "caption_post", "waiting_approval")
    assert (paths.runs_dir() / str(rid) / "feedback").read_text().splitlines() == ["", "Open with the question."]
    assert (await client.get(f"/content/{cid}")).json()["status"] == "draft"
    bad = await client.post(f"/content/{cid}/redo", json={"from": "render", "note": "x"})
    assert bad.status_code == 422


async def test_posts_move_post_now_and_resolve(client, state):
    from datetime import datetime, timedelta, timezone
    ch = channel(state.conn)
    cid = content(state.conn, ch, status="ready")
    acc = state.conn.execute("select account_id from channel where id=?", (ch,)).fetchone()["account_id"]
    from sma.publish.calendar import schedule_ready
    assert schedule_ready(state.conn, state.store, datetime.now(timezone.utc)) == 1
    posts = (await client.get("/posts")).json()
    assert len(posts) == 1 and posts[0]["title"] == "Why is ice slippery?" and posts[0]["account_id"] == acc
    pid = posts[0]["id"]
    later = (datetime.now(timezone.utc) + timedelta(days=3)).replace(microsecond=0)
    r = await client.patch(f"/posts/{pid}", json={"scheduled_at": later.isoformat()})
    assert datetime.fromisoformat(r.json()["scheduled_at"]) == later
    assert (await client.patch(f"/posts/{pid}", json={"scheduled_at": "not a time"})).status_code == 422
    r = await client.post(f"/posts/{pid}/now")
    assert datetime.fromisoformat(r.json()["scheduled_at"]) <= datetime.now(timezone.utc)
    state.conn.execute("update post set status='needs_human' where id=?", (pid,))
    assert (await client.patch(f"/posts/{pid}", json={"scheduled_at": later.isoformat()})).status_code == 409
    r = await client.post(f"/posts/{pid}/resolve", json={"published": True, "url": "https://tiktok.com/@why/1"})
    assert r.json()["status"] == "published"
    assert (await client.get(f"/content/{cid}")).json()["status"] == "published"


async def test_connect_an_account(client, state, monkeypatch):
    from sma import secrets
    from sma.publish import youtube
    p = state.conn.execute("insert into platform(key, name) values ('youtube','YouTube')").lastrowid
    a = state.conn.execute("insert into account(platform_id, handle) values (?, 'why')", (p,)).lastrowid
    calls = []

    async def fake_sign_in(account_id, open_url, **k):
        calls.append(account_id)
        secrets.set_account_token(account_id, '{"refresh_token": "r"}')

    monkeypatch.setattr(youtube, "sign_in", fake_sign_in)
    assert (await client.get(f"/accounts/{a}/connection")).json()["connected"] is False
    from datetime import datetime, timedelta, timezone
    for k in ("metrics", "engage"):
        state.extra[k].skip_until[a] = datetime.now(timezone.utc) + timedelta(hours=1)  # waiting after a refused read
    r = await client.post(f"/accounts/{a}/connection")
    assert r.status_code == 200 and calls == [a]
    assert all(a not in state.extra[k].skip_until for k in ("metrics", "engage"))  # a fresh login is used at once
    d = (await client.get(f"/accounts/{a}/connection")).json()
    assert d["connected"] is True and d["platform"] == "youtube" and "refresh_token" not in str(d)
    assert (await client.delete(f"/accounts/{a}/connection")).status_code == 200
    assert (await client.get(f"/accounts/{a}/connection")).json()["connected"] is False
    t = state.conn.execute("insert into platform(key, name) values ('instagram','Instagram')").lastrowid
    b = state.conn.execute("insert into account(platform_id, handle) values (?, 'x')", (t,)).lastrowid
    assert (await client.post(f"/accounts/{b}/connection")).status_code == 422


SLOW = """name: slow
steps:
  - {id: script, type: demo.sleep, params: {seconds: 30, ticks: 30}}
"""


def scheduled(state, status="ready"):
    from datetime import datetime, timezone
    from sma.publish.calendar import schedule_ready
    cid = content(state.conn, channel(state.conn), status=status)
    schedule_ready(state.conn, state.store, datetime.now(timezone.utc))
    pid = state.conn.execute("select id from post where content_id=?", (cid,)).fetchone()["id"]
    return cid, pid


async def test_reject_a_scheduled_video_cancels_its_post(client, state):
    cid, pid = scheduled(state)
    r = await client.post(f"/content/{cid}/reject", json={"reason": "wrong fact"})
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert state.conn.execute("select status from post where id=?", (pid,)).fetchone()["status"] == "cancelled"


async def test_cancel_a_post_and_bring_it_back(client, state):
    from datetime import datetime, timezone
    from sma.publish.calendar import schedule_ready
    cid, pid = scheduled(state)
    r = await client.post(f"/posts/{pid}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert (await client.get(f"/content/{cid}")).json()["status"] == "rejected"
    state.conn.execute("update post set status='published' where id=?", (pid,))
    assert (await client.post(f"/posts/{pid}/cancel")).status_code == 409  # what is out cannot be taken back
    state.conn.execute("update post set status='cancelled' where id=?", (pid,))
    state.conn.execute("update content set status='ready' where id=?", (cid,))  # made again and approved again
    assert schedule_ready(state.conn, state.store, datetime.now(timezone.utc)) == 1
    assert state.conn.execute("select status from post where id=?", (pid,)).fetchone()["status"] == "scheduled"
    assert (await client.get(f"/content/{cid}")).json()["status"] == "scheduled"


async def test_a_scheduled_or_published_video_cannot_be_run_again(client, state):
    from sma.workflow.runner import InvalidTransition
    state.workflows.save(REVIEWED, set(steps.registry()))
    rid = await state.runner.start("reviewed", None)
    await wait_step(state.conn, rid, "caption_post", "waiting_approval")
    cid = content(state.conn, channel(state.conn), rid, status="scheduled")
    for st in ("scheduled", "publishing", "published"):
        state.conn.execute("update content set status=? where id=?", (st, cid))
        with pytest.raises(InvalidTransition, match="cancel"):
            await state.runner.rerun_from(rid, "script")
        assert (await client.post(f"/runs/{rid}/steps/script/rerun")).status_code == 409


async def test_redo_cannot_race_the_calendar(client, state, monkeypatch):
    from datetime import datetime, timezone
    from sma.publish.calendar import schedule_ready
    cid = content(state.conn, channel(state.conn), run_id=None, status="ready")
    state.conn.execute("update content set run_id=(select max(id) from run) where id=?", (cid,))
    state.workflows.save(REVIEWED, set(steps.registry()))
    rid = await state.runner.start("reviewed", None)
    state.conn.execute("update content set run_id=? where id=?", (rid, cid))

    async def slow_redo(run_id, step_id, note):
        await asyncio.sleep(0)
        schedule_ready(state.conn, state.store, datetime.now(timezone.utc))  # the tick runs while redo waits
    monkeypatch.setattr(state.runner, "redo", slow_redo)
    r = await client.post(f"/content/{cid}/redo", json={"from": "script", "note": "again"})
    assert r.status_code == 200 and r.json()["status"] == "draft"
    assert state.conn.execute("select count(*) n from post where content_id=?", (cid,)).fetchone()["n"] == 0


async def test_reject_during_a_run_stops_the_run(client, state):
    state.workflows.save(SLOW, set(steps.registry()))
    rid = await state.runner.start("slow", None)
    await wait_step(state.conn, rid, "script", "running")
    cid = content(state.conn, channel(state.conn), rid, status="draft")
    assert (await client.post(f"/content/{cid}/reject", json={"reason": "no"})).status_code == 200
    assert state.conn.execute("select status from run where id=?", (rid,)).fetchone()["status"] == "cancelled"


def test_sign_in_opens_the_chosen_browser():
    import pydantic
    from sma.api.content import open_command
    from sma.config.schema import Publishing
    assert open_command("", "https://x.test/a?b=1") == ["/usr/bin/open", "https://x.test/a?b=1"]  # the Mac's default browser
    assert open_command("Brave Browser", "https://x.test/") == ["/usr/bin/open", "-a", "Brave Browser", "https://x.test/"]
    assert Publishing().sign_in_browser == ""
    with pytest.raises(pydantic.ValidationError):
        Publishing(sign_in_browser="Brave; rm -rf ~")


async def test_an_edited_caption_reaches_posts_waiting_for_a_person(client, state):
    cid, pid = scheduled(state)
    state.conn.execute("update post set status='needs_human' where id=?", (pid,))
    await client.patch(f"/content/{cid}", json={"caption": "New words."})
    assert state.conn.execute("select caption from post where id=?", (pid,)).fetchone()[0].startswith("New words.")
    state.conn.execute("update content set status='published' where id=?", (cid,))
    assert (await client.patch(f"/content/{cid}", json={"caption": "Too late."})).status_code == 409


async def test_post_now_answers_before_the_upload_ends(client, state):
    import time
    cid, pid = scheduled(state)

    class Slow:
        key, formats = "fake", ["9x16"]

        async def publish(self, post, files):
            await asyncio.sleep(1.5)
            raise RuntimeError("never mind")

    v = paths.home() / "clip.mp4"
    v.write_bytes(b"video")
    state.conn.execute("update content set videos_json=? where id=?", (json.dumps({"9x16": str(v)}), cid))
    svc = state.extra["publisher"]
    svc.adapters["fake"] = Slow()
    state.conn.execute("update post set adapter='fake' where id=?", (pid,))
    t = time.monotonic()
    r = await client.post(f"/posts/{pid}/now")
    assert r.status_code == 200 and time.monotonic() - t < 1


async def test_the_posts_range_takes_z_times(client, state):
    from datetime import datetime, timedelta, timezone
    cid, pid = scheduled(state)
    at = datetime.fromisoformat(state.conn.execute("select scheduled_at from post where id=?", (pid,)).fetchone()[0])
    z = lambda d: d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    got = (await client.get("/posts", params={"start": z(at - timedelta(minutes=1)), "end": z(at + timedelta(minutes=1))})).json()
    assert [p["id"] for p in got] == [pid]
    assert (await client.get("/posts", params={"start": "soon"})).status_code == 422


async def test_a_connected_account_that_lacks_a_permission_says_so(client, state):
    from sma import secrets
    p = state.conn.execute("insert into platform(key, name) values ('tiktok','TikTok')").lastrowid
    a = state.conn.execute("insert into account(platform_id, handle, health) values (?, 'why', 'needs_scope')", (p,)).lastrowid
    secrets.set_account_token(a, '{"refresh_token": "r", "access_token": "x", "expires_at": 9999999999}')
    d = (await client.get(f"/accounts/{a}/connection")).json()
    assert d["connected"] is True and d["ok"] is False and "sign in again" in d["message"].lower()
