import asyncio

import httpx
import pytest

from sma.agents.json_agent import load_schema, problems_of, render
from sma.config.schema import AppConfig
from sma.research import sources
from sma.steps import research
from sma.workflow.errors import StepFailed

RSS = """<?xml version="1.0"?><rss xmlns:ht="https://trends.google.com/trending/rss" version="2.0"><channel>
<item><title>solar eclipse</title><ht:approx_traffic>100,000+</ht:approx_traffic><link>https://t/1</link>
<ht:news_item><ht:news_item_title>Eclipse today</ht:news_item_title><ht:news_item_url>https://n/1</ht:news_item_url></ht:news_item></item>
<item><title>xxx videos</title><ht:approx_traffic>5000+</ht:approx_traffic></item></channel></rss>"""
TOPIC = {"topic": "Why is the sea salty?", "angle": "Rivers bring salt", "why_now": "always", "keywords": ["sea", "salt"],
         "hook_idea": "Rivers are fresh. The sea is not.", "image_ideas": ["salt flat", "river"]}
FACTS = {"facts": [{"claim": f"c{i}", "source_url": f"https://site{i % 2}.org/{i}", "source_name": "S"} for i in range(4)],
         "correction": None}


@pytest.fixture(autouse=True)
def names(monkeypatch):
    """No test asks a real name server."""
    real = research.lookup

    async def lookup(host):
        return ["93.184.216.34"] if host.endswith(".org") else [] if host.endswith(".com") else await real(host)
    monkeypatch.setattr(research, "lookup", lookup)


def http(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_trends_parses_google_rss_and_drops_adult_items():
    seen = []

    def h(req):
        seen.append(str(req.url))
        return httpx.Response(200, text=RSS)
    items = await sources.fetch("google_trends", "US", "en", "x", http(h))
    assert [(i.title, i.score, i.url) for i in items] == [("solar eclipse (Eclipse today)", 100000.0, "https://n/1")]
    assert seen == ["https://trends.google.com/trending/rss?geo=US"]


async def test_wikipedia_looks_back_when_yesterday_is_not_ready():
    calls = []

    def h(req):
        calls.append(req.url.path)
        if len(calls) == 1:
            return httpx.Response(404)
        return httpx.Response(200, json={"items": [{"articles": [
            {"article": "Main_Page", "views": 9}, {"article": "Special:Search", "views": 8}, {"article": "Blue_whale", "views": 7}]}]})
    items = await sources.fetch("wikipedia", "US", "en", "x", http(h))
    assert [i.title for i in items] == ["Blue whale"] and len(calls) == 2


async def test_reddit_skipped_for_vi():
    assert await sources.fetch("reddit", "VN", "vi", "x", http(lambda r: pytest.fail("no request expected"))) == []


async def test_scan_survives_a_dead_source_and_reuses_fresh_rows(make_ctx, monkeypatch, conn):
    calls = []

    async def fetch(source, country, lang, topic):
        calls.append(source)
        if source == "reddit":
            raise httpx.ConnectError("blocked")
        return [sources.TrendItem(source, f"{source} item", "u", 1, country)]
    monkeypatch.setattr(sources, "fetch", fetch)
    out = await research.trend_scan(make_ctx("trend_scan"))
    assert {i["source"] for i in out["items"]} == {"google_trends", "wikipedia", "news"}
    calls.clear()
    again = await research.trend_scan(make_ctx("trend_scan"))
    assert len(again["items"]) == 3 and calls == ["reddit"]


async def test_topic_pick_excludes_recent_topics(make_ctx, agent, conn):
    first = make_ctx("topic_pick")
    agent.answers = [TOPIC]
    await research.topic_pick(first)
    agent.answers = [TOPIC, {**TOPIC, "topic": "Why is snow white?"}]
    out = await research.topic_pick(make_ctx("topic_pick"))
    assert "- Why is the sea salty?" in agent.calls[1]["prompt"]
    assert "already used" in agent.calls[2]["prompt"] and out["topic"] == "Why is snow white?"
    assert conn.execute("select count(*) from content").fetchone()[0] == 2
    agent.answers = [TOPIC]  # running the step again may keep its own topic, and adds no second row
    await research.topic_pick(first)
    assert conn.execute("select count(*) from content").fetchone()[0] == 2


async def test_owner_topic_is_passed_on(make_ctx, agent):
    agent.answers = [TOPIC]
    await research.topic_pick(make_ctx("topic_pick", params={"topic": "Why do cats purr?"}))
    assert "Why do cats purr?" in agent.calls[0]["prompt"]


async def test_dead_source_is_sent_back(make_ctx, agent, monkeypatch):
    real = research.dead_links
    t = httpx.MockTransport(lambda r: httpx.Response(404 if r.url.path == "/1" else 403))
    monkeypatch.setattr(research, "dead_links", lambda urls: real(urls, t))
    good = {"facts": [*FACTS["facts"][:1], *FACTS["facts"][2:], {"claim": "x", "source_url": "https://site1.org/9", "source_name": "S"}],
            "correction": None}
    agent.answers = [FACTS, good]
    out = await research.research_facts(make_ctx("research_facts", inputs={"topic_pick": TOPIC}))
    assert out == good and "https://site1.org/1" in agent.calls[1]["prompt"]
    assert agent.calls[0]["tools"] == ["WebSearch", "WebFetch"]


async def test_local_addresses_are_never_fetched():
    t = httpx.MockTransport(lambda r: pytest.fail("no request expected"))
    urls = ["http://127.0.0.1:8765/x", "http://localhost/x", "http://10.0.0.1/", "http://127.1:8765/", "http://[::1]/"]
    assert await research.dead_links(urls, t) == urls


async def test_broken_addresses_and_unknown_hosts_are_dead_links():
    t = httpx.MockTransport(lambda r: httpx.Response(200))
    bad = ["https://site.org:abc/x", "http://[abc/x", "ftp://site.org/x", "https://made-up.com/"]
    assert await research.dead_links([*bad, "https://site.org/"], t) == bad
    assert await research.dead_links(["https://made-up.com/"], t) == []  # nothing answers: this computer is offline


async def test_two_runs_do_not_take_the_same_topic(make_ctx, agent, conn):
    other = {**TOPIC, "topic": "Why is ice slippery?"}
    agent.answers = [TOPIC, TOPIC, other]
    one, two = make_ctx("topic_pick"), make_ctx("topic_pick")
    got = await asyncio.gather(research.topic_pick(one), research.topic_pick(two))
    assert {g["topic"] for g in got} == {TOPIC["topic"], other["topic"]}


async def test_run_json_gives_up_with_the_reason(make_ctx, agent):
    agent.answers = [{"topic": "x"}] * 3
    with pytest.raises(StepFailed, match="angle"):
        await research.topic_pick(make_ctx("topic_pick"))
    assert len(agent.calls) == 3


def test_collected_text_is_not_expanded():
    v = dict.fromkeys(("channel", "channel_topic", "persona", "playbook", "language", "recent", "wish"), "x")
    assert "<<persona>>" in render("topic_pick", {**v, "trends": "<<persona>>"})


async def test_problems_name_the_field():
    bad = {**TOPIC, "keywords": []}
    assert (await problems_of(bad, load_schema("topic"), None))[0].startswith("keywords")


def test_defaults_know_every_source():
    assert set(AppConfig().research.sources) <= set(sources.SOURCES)
