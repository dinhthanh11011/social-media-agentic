import asyncio

import httpx
import pytest
from starlette.testclient import TestClient

from sma.api.app import EngineState, create_app
from sma import paths

H = {"Authorization": "Bearer test-token"}


@pytest.fixture
def state():
    s = EngineState.open(paths.home())
    yield s
    s.conn.close()


@pytest.fixture
async def client(state):
    app = create_app(state)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", headers=H) as c:
        yield c


async def test_health_no_auth(state):
    app = create_app(state)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        r = await c.get("/health")
        assert r.status_code == 200 and r.json()["ok"] is True


async def test_requires_token(state):
    app = create_app(state)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.get("/channels")).status_code == 401
        assert (await c.get("/channels", headers={"Authorization": "Bearer wrong"})).status_code == 401


async def test_channel_crud(client):
    p = (await client.post("/platforms", json={"key": "tiktok", "name": "TikTok"})).json()
    a = (await client.post("/accounts", json={"platform_id": p["id"], "handle": "why", "display_name": "Why?"})).json()
    c = (await client.post("/channels", json={"account_id": a["id"], "name": "Why?", "topic": "science",
                                              "persona": {"tone": "curious"}, "brand": {}})).json()
    assert (await client.get(f"/channels/{c['id']}")).json()["persona"] == {"tone": "curious"}
    r = await client.patch(f"/channels/{c['id']}", json={"name": "Why!"})
    assert r.json()["name"] == "Why!"
    assert len((await client.get("/channels")).json()) == 1
    assert (await client.get("/channels/999")).status_code == 404


async def test_config_put_invalid_returns_422_with_key(client):
    r = await client.put("/config", json={"scope": "global", "scope_id": None, "key": "cadence.videos", "value": "x"})
    assert r.status_code == 422 and r.json()["key"] == "cadence.videos"


async def test_config_get_effective_and_source(client):
    await client.put("/config", json={"scope": "global", "scope_id": None, "key": "cadence.videos", "value": 2})
    r = (await client.get("/config", params={"scope": "global"})).json()
    assert r["effective"]["cadence"]["videos"] == 2 and r["source"]["cadence.videos"] == "global"
    assert r["layer"] == {"cadence": {"videos": 2}}
    await client.request("DELETE", "/config", json={"scope": "global", "scope_id": None, "key": "cadence.videos"})
    r = (await client.get("/config", params={"scope": "global"})).json()
    assert r["source"]["cadence.videos"] == "default"
    assert "properties" in (await client.get("/config/schema")).json()


async def test_workflows_list_get_put(client):
    wfs = (await client.get("/workflows")).json()
    assert "demo" in [w["name"] for w in wfs]
    d = (await client.get("/workflows/demo")).json()
    assert d["version"] >= 1 and "demo.sleep" in d["step_types"] and d["def"]["name"] == "demo"
    bad = await client.put("/workflows/demo", json={"yaml": "name: demo\nsteps:\n  - {id: a, type: nope}\n"})
    assert bad.status_code == 422
    ok = await client.put("/workflows/demo", json={"yaml": d["yaml"].replace("seconds: 1", "seconds: 0")})
    assert ok.json()["version"] == d["version"] + 1


async def wait_for(client, rid, statuses):
    for _ in range(500):
        r = (await client.get(f"/runs/{rid}")).json()
        if r["run"]["status"] in statuses:
            return r
        await asyncio.sleep(0.01)
    raise AssertionError(r["run"]["status"])


async def test_start_demo_run_and_poll_until_waiting_approval_then_approve(client):
    fast = ("name: quick\nsteps:\n  - {id: a, type: demo.sleep, gate: true, params: {seconds: 0, ticks: 1}}\n"
            "  - {id: b, type: demo.sleep, needs: [a], params: {seconds: 0, ticks: 1}}\n")
    assert (await client.put("/workflows/quick", json={"yaml": fast})).status_code == 200
    rid = (await client.post("/runs", json={"workflow": "quick", "channel_id": None, "params": {}})).json()["id"]
    r = await wait_for(client, rid, {"waiting_approval"})
    assert [s["step_id"] for s in r["steps"]] == ["a", "b"]
    assert r["artifacts"] and r["artifacts"][0]["kind"] == "text"
    art = await client.get(f"/artifacts/{r['artifacts'][0]['id']}")
    assert art.status_code == 200 and b"done" in art.content
    await client.post(f"/runs/{rid}/steps/a/approve")
    await wait_for(client, rid, {"succeeded"})
    logs = (await client.get(f"/runs/{rid}/steps/a/logs")).json()
    assert logs and "slept" in logs[-1]["line"]
    assert rid in [x["id"] for x in (await client.get("/runs")).json()]


async def test_progress_endpoint_updates_step(client, state):
    fast = "name: q2\nsteps:\n  - {id: a, type: demo.sleep, gate: true, params: {seconds: 0, ticks: 1}}\n"
    await client.put("/workflows/q2", json={"yaml": fast})
    rid = (await client.post("/runs", json={"workflow": "q2", "channel_id": None})).json()["id"]
    await wait_for(client, rid, {"waiting_approval"})
    r = await client.post(f"/runs/{rid}/steps/a/progress", json={"pct": 42, "message": "half"})
    assert r.status_code == 200
    row = state.conn.execute("select progress, message from step_run where run_id=?", (rid,)).fetchone()
    assert row["progress"] == 42 and row["message"] == "half"


async def test_secrets_never_returned(client):
    assert (await client.put("/secrets/pexels_api_key", json={"value": "SECRET"})).status_code == 200
    r = await client.get("/secrets")
    assert r.json()["pexels_api_key"] is True and "SECRET" not in r.text
    assert (await client.put("/secrets/bogus", json={"value": "x"})).status_code == 422


def test_ws_events_replay_since_id(state):
    e1 = state.bus.publish("x.one", {})
    state.bus.publish("x.two", {"k": 1})
    with TestClient(create_app(state)) as tc:
        with tc.websocket_connect(f"/events?since_id={e1.id}&token=test-token") as ws:
            assert ws.receive_json()["type"] == "hello"
            msg = ws.receive_json()
            assert msg["type"] == "x.two" and msg["payload"] == {"k": 1}


def test_ws_rejects_bad_token(state):
    with TestClient(create_app(state)) as tc:
        with pytest.raises(Exception):
            with tc.websocket_connect("/events?token=nope") as ws:
                ws.receive_json()


def test_engine_state_creates_token_on_open(memory_keyring, monkeypatch):
    monkeypatch.delenv("SMA_TOKEN")
    s = EngineState.open(paths.home())
    assert memory_keyring.get_password("SocialAgentic", "engine-token")
    s.conn.close()


async def test_approve_running_step_returns_409(client):
    y = "name: slow\nsteps:\n  - {id: a, type: demo.sleep, gate: true, params: {seconds: 0.5, ticks: 5}}\n"
    await client.put("/workflows/slow", json={"yaml": y})
    rid = (await client.post("/runs", json={"workflow": "slow"})).json()["id"]
    await wait_for(client, rid, {"running"})
    assert (await client.post(f"/runs/{rid}/steps/a/approve")).status_code == 409


def test_access_log_redacts_token():
    import logging
    from sma.cli import RedactToken
    rec = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                            ("127.0.0.1", "GET", "/events?since_id=3&token=SECRET123", "1.1", 101), None)
    RedactToken().filter(rec)
    assert "SECRET123" not in rec.getMessage() and "token=***" in rec.getMessage()


async def test_health_reports_last_event_id(client, state):
    ev = state.bus.publish("x", {})
    assert (await client.get("/health")).json()["last_event_id"] == ev.id


def test_events_start_with_hello(state):
    with TestClient(create_app(state)) as c, c.websocket_connect("/events?token=test-token") as ws:
        assert ws.receive_json()["type"] == "hello"


def test_events_notices_an_idle_disconnect(state):
    import time
    with TestClient(create_app(state)) as c:
        with c.websocket_connect("/events?token=test-token") as ws:
            ws.receive_json()
        for _ in range(100):
            if not state.bus._subs:
                break
            time.sleep(0.02)
        assert not state.bus._subs


async def test_run_detail_lists_live_agent_terminals(client, state, tmp_path):
    state.workflows.save("name: w\nsteps:\n  - {id: a, type: demo.sleep, params: {seconds: 0, ticks: 1}}\n",
                         {"demo.sleep"})
    rid = await state.runner.start("w", None)
    t = await state.terminals.open(["/bin/echo"], tmp_path, {}, "x", interactive=False)
    state.bus.publish("step.terminal", {"run_id": rid, "step_id": "a", "terminal_id": "gone"})
    state.bus.publish("step.terminal", {"run_id": rid, "step_id": "a", "terminal_id": t.id})
    assert (await client.get(f"/runs/{rid}")).json()["terminals"] == {"a": t.id}


async def test_a_channel_also_posts_to_other_accounts(client):
    t = (await client.post("/platforms", json={"key": "tiktok", "name": "TikTok"})).json()
    y = (await client.post("/platforms", json={"key": "youtube", "name": "YouTube"})).json()
    a = (await client.post("/accounts", json={"platform_id": t["id"], "handle": "why"})).json()
    b = (await client.post("/accounts", json={"platform_id": y["id"], "handle": "Why? (YouTube)"})).json()
    c = (await client.post("/channels", json={"account_id": a["id"], "name": "Why?"})).json()
    assert c["also_post_to"] == []
    r = await client.patch(f"/channels/{c['id']}", json={"also_post_to": [b["id"], a["id"], b["id"]]})
    assert r.status_code == 200 and r.json()["also_post_to"] == [b["id"]]  # its own account and repeats are dropped
    assert (await client.get(f"/channels/{c['id']}")).json()["also_post_to"] == [b["id"]]
    assert (await client.patch(f"/channels/{c['id']}", json={"also_post_to": [999]})).status_code == 422
    assert (await client.patch(f"/channels/{c['id']}", json={"also_post_to": []})).json()["also_post_to"] == []
