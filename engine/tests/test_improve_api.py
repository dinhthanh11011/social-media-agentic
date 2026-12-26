import json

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


@pytest.fixture
def ch(state):
    c = state.conn
    p = c.execute("insert into platform(key, name) values ('youtube','YouTube')").lastrowid
    a = c.execute("insert into account(platform_id, handle) values (?, 'UC1')", (p,)).lastrowid
    return c.execute("insert into channel(account_id, name, playbook_md) values (?, 'Why?', 'old')", (a,)).lastrowid


def soft(state, ch):
    from sma.improve import proposals
    return proposals.soft(state.conn, ch, "Shorter", "why", [{"key": "video.max_seconds", "value": 60, "reason": "r"}], "new")


async def test_list_get_apply_revert_reject(client, state, ch):
    pid = soft(state, ch)
    idea = state.conn.execute("insert into proposal(kind, title, status, source_json) values ('code','Idea','idea',?)",
                              (json.dumps({"sources": ["https://x"], "worth": "yes"}),)).lastrowid
    got = (await client.get("/proposals", params={"status": "pending"})).json()
    assert [p["id"] for p in got] == [pid] and "payload_json" not in got[0]
    one = (await client.get(f"/proposals/{idea}")).json()
    assert one["sources"] == ["https://x"] and one["worth"] == "yes"
    assert (await client.get("/proposals/999")).status_code == 404
    assert (await client.post(f"/proposals/{pid}/apply")).json()["status"] == "applied"
    assert state.store.resolve(channel_id=ch).values.video.max_seconds == 60
    assert (await client.post(f"/proposals/{pid}/revert")).json()["status"] == "reverted"
    assert (await client.post(f"/proposals/{pid}/revert")).status_code == 409
    assert (await client.post(f"/proposals/{idea}/reject")).json()["status"] == "rejected"
    assert (await client.post(f"/proposals/{idea}/reject")).status_code == 409
    assert (await client.get("/proposals", params={"limit": 0})).status_code == 200


async def test_apply_code_answers_409_when_busy_or_not_ready(client, state, ch):
    pid = state.conn.execute("insert into proposal(kind, title, status) values ('code','C','idea')").lastrowid
    r = await client.post(f"/proposals/{pid}/apply")
    assert r.status_code == 409 and "not a built" in r.json()["detail"]


async def test_build_runs_in_the_background_once(client, state, monkeypatch):
    pid = state.conn.execute("insert into proposal(kind, title, status) values ('code','C','idea')").lastrowid
    seen = []

    async def fake(p):
        seen.append(p)
    monkeypatch.setattr(state.extra["builder"], "build", fake)
    assert (await client.post(f"/proposals/{pid}/build")).status_code == 202
    await state.extra["builder"].lock.acquire()
    try:
        assert (await client.post(f"/proposals/{pid}/build")).status_code == 409
    finally:
        state.extra["builder"].lock.release()
    soft_id = state.conn.execute("insert into proposal(kind, title, status) values ('soft','S','pending')").lastrowid
    assert (await client.post(f"/proposals/{soft_id}/build")).status_code == 409


async def test_experiments_create_list_stop(client, state, ch):
    body = {"channel_id": ch, "dimension": "hook", "variants": [{"name": "A", "hint": "a"}, {"name": "B", "hint": "b"}]}
    eid = (await client.post("/experiments", json=body)).json()["id"]
    assert (await client.post("/experiments", json=body)).status_code == 409
    got = (await client.get("/experiments", params={"channel_id": ch})).json()
    assert got[0]["id"] == eid and got[0]["variants"][1]["name"] == "B" and got[0]["result"] is None and got[0]["counts"] == {"A": 0, "B": 0}
    assert (await client.post(f"/experiments/{eid}/stop")).json()["status"] == "stopped"


async def test_learn_and_scout_run_now(client, state, ch, monkeypatch):
    async def learn(cid, now, force=False):
        return {"skipped": "no numbers yet", "channel": cid, "force": force}

    async def scout(now):
        return 2
    monkeypatch.setattr(state.extra["learn"], "run", learn)
    monkeypatch.setattr(state.extra["scout"], "run", scout)
    assert (await client.post("/learn/run", params={"channel_id": ch})).json() == {"skipped": "no numbers yet", "channel": ch,
                                                                                "force": True}
    assert (await client.post("/learn/run", params={"channel_id": 999})).status_code == 404
    assert (await client.post("/scout/run")).json() == {"ideas": 2}
