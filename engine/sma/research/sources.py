"""What people look at today. Every source is free, needs no key, and may fail without stopping a run."""
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import feedparser
import httpx

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh) feed-reader/1.0"}
SUBREDDITS = {"en": ["todayilearned", "askscience", "explainlikeimfive", "science"]}
WIKI_SKIP = re.compile(r"^(Main_Page|Trang_Chính|[^:]+:[^_].*|\d{4}.*|Deaths_in_.*|List_of_.*)$")

ADULT = re.compile(r"xnxx|xvideos|xxx|porn|sex\b|tình dục|khiêu dâm|hentai|onlyfans", re.I)


@dataclass
class TrendItem:
    source: str
    title: str
    url: str
    score: float
    country: str


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(headers=HEADERS, timeout=15, follow_redirects=True)


async def _get(http: httpx.AsyncClient, url: str, **params) -> httpx.Response:
    r = await http.get(url, params=params or None)
    r.raise_for_status()
    return r


async def google_trends(http, country, lang, topic) -> list[TrendItem]:
    feed = feedparser.parse((await _get(http, "https://trends.google.com/trending/rss", geo=country)).content)
    out = []
    for e in feed.entries:
        traffic = re.sub(r"\D", "", e.get("ht_approx_traffic", "")) or "0"
        news = e.get("ht_news_item_title", "")
        out.append(TrendItem("google_trends", f"{e.title} ({news})" if news else e.title,
                             e.get("ht_news_item_url", e.get("link", "")), float(traffic), country))
    return out


async def wikipedia(http, country, lang, topic) -> list[TrendItem]:
    """The most read articles; the list of a day is ready some hours after it ends, so look back up to three days."""
    for back in (1, 2, 3):
        day = datetime.now(timezone.utc) - timedelta(days=back)
        r = await http.get("https://wikimedia.org/api/rest_v1/metrics/pageviews/top/"
                           f"{lang}.wikipedia/all-access/{day:%Y/%m/%d}")
        if r.status_code == 404:
            continue
        r.raise_for_status()
        return [TrendItem("wikipedia", a["article"].replace("_", " "),
                          f"https://{lang}.wikipedia.org/wiki/{quote(a['article'])}", float(a["views"]), country)
                for a in r.json()["items"][0]["articles"][:80] if not WIKI_SKIP.match(a["article"])]
    return []


async def reddit(http, country, lang, topic) -> list[TrendItem]:
    out = []
    for sub in SUBREDDITS.get(lang, []):
        data = (await _get(http, f"https://www.reddit.com/r/{sub}/top.json", t="day", limit=15)).json()
        out += [TrendItem("reddit", c["data"]["title"], "https://www.reddit.com" + c["data"]["permalink"],
                          float(c["data"]["score"]), country) for c in data["data"]["children"]]
    return out


async def news(http, country, lang, topic) -> list[TrendItem]:
    if not topic.strip():
        return []
    r = await _get(http, "https://news.google.com/rss/search", q=topic, hl=lang, gl=country, ceid=f"{country}:{lang}")
    # Google ranks by relevance and gives no count: the position is the score.
    return [TrendItem("news", e.title, e.link, float(100 - i), country)
            for i, e in enumerate(feedparser.parse(r.content).entries[:30])]


SOURCES = {f.__name__: f for f in (google_trends, wikipedia, reddit, news)}


async def fetch(source: str, country: str, lang: str, topic: str, http: httpx.AsyncClient | None = None) -> list[TrendItem]:
    if source not in SOURCES:
        raise ValueError(f"unknown trend source {source}; known: {', '.join(SOURCES)}")
    if http is None:
        async with client() as c:
            return await fetch(source, country, lang, topic, c)
    return [i for i in await SOURCES[source](http, country, lang, topic) if not ADULT.search(i.title)]
