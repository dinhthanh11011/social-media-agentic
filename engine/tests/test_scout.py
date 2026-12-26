import json
from datetime import datetime, timedelta, timezone

from sma.config.store import ConfigStore
from sma.events import EventBus
from sma.improve import state
from sma.improve.scout import ScoutService

NOW = datetime.now(timezone.utc)


def idea(title, **kw):
    return {"title": title, "summary": "s", "kind": "code", "sources": ["https://github.com/x/y"], "worth": "yes",
            "reason": "r", "free": True, "effort": "small", **kw}


class Searcher:
    def __init__(self, ideas):
        self.ideas, self.prompts = ideas, []

    async def ask(self, prompt, channel_id=None):
        self.prompts.append(prompt)
        return {"ideas": json.loads(json.dumps(self.ideas))}


def svc(conn, ideas):
    return ScoutService(conn, EventBus(conn), ConfigStore(conn), Searcher(ideas))


async def test_weekly_schedule_and_off(conn):
    s = svc(conn, [idea("A")])
    await s.tick(NOW)
    await s.idle()
    await s.tick(NOW + timedelta(days=6))
    await s.idle()
    assert len(s.searcher.prompts) == 1
    await s.tick(NOW + timedelta(days=7, minutes=1))
    await s.idle()
    assert len(s.searcher.prompts) == 2
    ConfigStore(conn).set("global", None, "self_improve.rnd_schedule", "off")
    await s.tick(NOW + timedelta(days=30))
    await s.idle()
    assert len(s.searcher.prompts) == 2
    ConfigStore(conn).set("global", None, "self_improve.rnd_schedule", "daily")
    await s.tick(NOW + timedelta(days=31))
    await s.idle()
    assert len(s.searcher.prompts) == 3


async def test_ideas_need_a_source_and_must_be_free(conn):
    s = svc(conn, [idea("Kept"), idea("Paid", free=False), idea("No source", sources=[]),
                   idea("Bad source", sources=["ftp://x"])])
    assert await s.run(NOW) == 1
    r = conn.execute("select kind, title, status, source_json from proposal").fetchall()
    assert [(x["kind"], x["title"], x["status"]) for x in r] == [("code", "Kept", "idea")]
    src = json.loads(r[0]["source_json"])
    assert src["sources"] == ["https://github.com/x/y"] and src["worth"] == "yes" and src["effort"] == "small"


async def test_known_titles_are_skipped(conn):
    conn.execute("insert into proposal(kind, title, status) values ('code', 'Faster Captions', 'rejected')")
    s = svc(conn, [idea("faster captions"), idea("New one"), idea("new one")])
    assert await s.run(NOW) == 1
    assert "Faster Captions" in s.searcher.prompts[0]


async def test_budget_blocked_skips(conn):
    ConfigStore(conn).set("global", None, "budget.monthly_cap_usd", 0)
    s = svc(conn, [idea("A")])
    assert await s.run(NOW) == 0 and not s.searcher.prompts
    assert state.get(conn, "rnd:last") is None
