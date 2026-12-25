"""Find what to talk about: trend_scan -> topic_pick -> research_facts."""
import asyncio
import ipaddress
import socket
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import httpx

from ..agents.json_agent import run_json
from ..research import sources
from ..workflow.steps import StepContext, step_type
from .common import channel, channel_vars


@step_type("trend_scan")
async def trend_scan(ctx: StepContext) -> dict:
    """A source that fails is logged and left out: a video never waits for a trend list."""
    ch, cfg, lang = channel(ctx), ctx.config.research, ctx.config.content.language
    country, limit = cfg.country.get(lang, "US"), int(ctx.params.get("limit", 30))
    per_source = max(1, limit // max(1, len(cfg.sources)))

    async def one(source: str) -> list[dict]:
        since = datetime.now(timezone.utc) - timedelta(hours=cfg.refresh_hours)
        key = f"{source}:{lang}" + (f":{ch.topic}" if source == "news" else "")
        rows = ctx.conn.execute(
            "select source, country, title, url, score from trend_item where country=? and data_json=? and fetched_at>=? "
            "order by score desc limit ?", (country, key, since.strftime("%Y-%m-%d %H:%M:%S"), per_source)).fetchall()
        if rows:
            return [dict(r) for r in rows]
        try:
            items = await sources.fetch(source, country, lang, ch.topic)
        except Exception as e:  # whatever a feed sends, the video goes on
            await ctx.log(f"{source} is not available today: {type(e).__name__} {str(e)[:150]}")
            return []
        for i in items:
            ctx.conn.execute("insert into trend_item(source, country, title, url, score, data_json) values (?,?,?,?,?,?)",
                             (i.source, i.country, i.title, i.url, i.score, key))
        return [asdict(i) for i in sorted(items, key=lambda i: -i.score)[:per_source]]

    found = await asyncio.gather(*(one(s) for s in cfg.sources))
    items = [i for group in found for i in group]
    await ctx.log(f"{len(items)} trends from {sum(1 for g in found if g)} of {len(cfg.sources)} sources")
    return {"items": items}


def recent_topics(ctx: StepContext, days: int = 60) -> list[str]:
    rows = ctx.conn.execute(
        "select topic from content where channel_id=? and ifnull(run_id, 0)<>? and topic<>'' "
        "and created_at>=datetime('now', ?) order by id desc", (ctx.channel_id, ctx.run_id, f"-{days} days"))
    return [r["topic"] for r in rows]


@step_type("topic_pick")
async def topic_pick(ctx: StepContext) -> dict:
    """`params.topic` fixes the subject; the agent then only finds the angle."""
    recent = recent_topics(ctx)
    wish = str(ctx.params.get("topic") or "").strip()
    trends = [f"- [{i['source']}] {i['title'][:160]}" for i in ctx.inputs.get("trend_scan", {}).get("items", [])]

    def check(d: dict) -> list[str]:
        seen = {t.casefold().strip(" ?") for t in recent_topics(ctx)}  # another run may have taken one meanwhile
        return [f"topic: \"{d['topic']}\" was already used"] if not wish and d["topic"].casefold().strip(" ?") in seen else []

    out = await run_json(ctx, "topic_pick", {
        **channel_vars(ctx), "recent": "\n".join(f"- {t}" for t in recent) or "none yet",
        "trends": "\n".join(trends) or "no list today",
        "wish": f"The channel owner has already chosen the topic: \"{wish}\". Keep it and find the best angle on it." if wish else "",
    }, schema="topic", check=check)
    # Reserves the topic, so that another run cannot pick it while this one is still working.
    row = ctx.conn.execute("select id from content where run_id=?", (ctx.run_id,)).fetchone()
    if row:
        ctx.conn.execute("update content set topic=?, title=? where id=?", (out["topic"], out["topic"], row["id"]))
    else:
        ctx.conn.execute("insert into content(channel_id, run_id, topic, title, status) values (?,?,?,?,'draft')",
                         (ctx.channel_id, ctx.run_id, out["topic"], out["topic"]))
    return out


HOME_NETS = [ipaddress.ip_network(n) for n in ("0.0.0.0/8", "10.0.0.0/8", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
                                               "192.168.0.0/16", "::/127", "fc00::/7", "fe80::/10")]


async def lookup(host: str) -> list[str]:
    """The addresses of a host; empty = there is no such host."""
    try:
        return [a[4][0] for a in await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)]
    except (OSError, UnicodeError):
        return []


def _at_home(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return any(ip in n for n in HOME_NETS if n.version == ip.version)


async def dead_links(urls: list[str], transport: httpx.AsyncBaseTransport | None = None) -> list[str]:
    """Pages that certainly do not exist. A site that refuses robots or is slow gets the benefit of the doubt."""
    async with httpx.AsyncClient(headers=sources.HEADERS, timeout=12, follow_redirects=False, transport=transport) as http:
        async def dead(url: str) -> bool | None:
            """None: the host has no address."""
            try:
                parts = urlparse(url)
                parts.port  # raises when it is no number
                if parts.scheme not in ("http", "https") or not parts.hostname:
                    return True
                addresses = await lookup(parts.hostname)
                if not addresses:
                    return None
                if any(map(_at_home, addresses)):
                    return True
                async with http.stream("GET", url) as r:
                    return r.status_code in (404, 410)
            except httpx.HTTPError:
                return False
            except (httpx.InvalidURL, ValueError):
                return True
        found = await asyncio.gather(*(dead(u) for u in urls))
    if False in found:  # without that, no name was found because this computer is offline
        found = [d is not False for d in found]
    return [u for u, d in zip(urls, found) if d]


@step_type("research_facts")
async def research_facts(ctx: StepContext) -> dict:
    topic = ctx.inputs["topic_pick"]

    async def check(d: dict) -> list[str]:
        urls = sorted({f["source_url"] for f in d["facts"]})
        problems = [f"this page does not exist, find a real source: {u}" for u in await dead_links(urls)]
        if len({urlparse(u).hostname for u in urls}) < 2:
            problems.append("all facts come from one site; confirm them with at least one more")
        return problems

    return await run_json(ctx, "research_facts", {
        **channel_vars(ctx), **{k: topic[k] for k in ("topic", "angle", "hook_idea")},
    }, schema="facts", tools=["WebSearch", "WebFetch"], check=check)


def facts_text(facts: dict) -> str:
    lines = [f"- {f['claim']} ({f['source_name']})" for f in facts["facts"]]
    if facts.get("correction"):
        lines.append(f"- Correction to the angle: {facts['correction']}")
    return "\n".join(lines)
