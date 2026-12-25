"""Photo search. Openverse, Wikimedia Commons and NASA need no key; Pexels joins when its key is set. Only licences that allow edits in a
video without share-alike: CC BY (credited), CC0, public domain, Pexels."""
import asyncio
import html
import re
import time
from dataclasses import dataclass

import httpx

from ...secrets import get_secret

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh) media-fetcher/1.0"}
MAX_BYTES = 30_000_000


@dataclass
class Photo:
    source: str
    title: str
    thumb: str
    urls: list[str]  # best first; the next one is tried when a download fails
    credit: str = ""  # empty = none needed


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(headers=HEADERS, timeout=25, follow_redirects=True)


async def pexels(http: httpx.AsyncClient, query: str, n: int) -> list[Photo]:
    key = get_secret("pexels_api_key")
    if not key:
        return []
    r = await http.get("https://api.pexels.com/v1/search", params={"query": query, "per_page": n, "size": "large"},
                       headers={"Authorization": key})
    r.raise_for_status()
    return [Photo("Pexels", p.get("alt") or query, p["src"]["medium"], [p["src"]["original"], p["src"]["large2x"]],
                  f"{p['photographer']} / Pexels") for p in r.json().get("photos", [])]


PATIENCE = 65  # a rest up to this many seconds is waited out


class Pacer:
    """Keeps a free service within its limits: one call at a time, `gap` seconds apart, and none while it says no."""

    def __init__(self, gap: float):
        self.gap, self.lock, self.next, self.closed = gap, asyncio.Lock(), 0.0, 0.0

    async def get(self, http: httpx.AsyncClient, url: str, params: dict) -> httpx.Response:
        async with self.lock:
            if 0 < self.closed - time.monotonic() <= PATIENCE:
                await asyncio.sleep(self.closed - time.monotonic())
            now = time.monotonic()
            if now < self.closed:
                raise RuntimeError(f"resting for {self.closed - now:.0f} s after too many requests")
            await asyncio.sleep(max(0.0, self.next - now))
            self.next = time.monotonic() + self.gap
            r = await http.get(url, params=params)
            if r.status_code == 429:
                after = r.headers.get("retry-after", "")
                self.closed = time.monotonic() + (int(after) if after.isdigit() else 60)
            r.raise_for_status()
            return r


# Openverse allows 20 calls a minute without an account.
OPENVERSE, COMMONS = Pacer(3.1), Pacer(1.0)


async def openverse(http: httpx.AsyncClient, query: str, n: int) -> list[Photo]:
    r = await OPENVERSE.get(http, "https://api.openverse.org/v1/images/", {
        "q": query, "license": "by,cc0,pdm", "extension": "jpg", "mature": "false", "page_size": 20})
    out = []
    for p in r.json().get("results", []):
        if min(p.get("width") or 0, p.get("height") or 0) < 700 or (p.get("filesize") or 0) > MAX_BYTES:
            continue
        lic = {"by": f"CC BY {p.get('license_version') or ''}".strip(), "cc0": "CC0"}.get(p["license"], "public domain")
        out.append(Photo("Openverse", p.get("title") or query, p["thumbnail"], [p["url"]],
                         f"{(p.get('creator') or 'Unknown')[:50]} / {lic}"))
    return out[:n]


def _commons_sizes(i: dict) -> list[str]:
    """A 1920 px copy first: originals are huge and their server allows only a few at a time."""
    small = re.sub(r"/\d+px-(?=[^/]+$)", "/1920px-", i["thumburl"])
    return [small, i["url"]] if i.get("width", 0) > 1920 and small != i["thumburl"] else [i["url"]]


async def commons(http: httpx.AsyncClient, query: str, n: int) -> list[Photo]:
    ask = {
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 20,
        "gsrsearch": f"filetype:bitmap filew:>1200 {query}", "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": 330, "iiextmetadatafilter": "LicenseShortName|Artist"}
    for wait in (3, 6, None):  # its search is often busy for a moment
        data = (await COMMONS.get(http, "https://commons.wikimedia.org/w/api.php", ask)).json()
        if "error" not in data:
            break
        if wait is None or "busy" not in data["error"].get("code", ""):
            raise RuntimeError(data["error"].get("info", "search failed"))
        await asyncio.sleep(wait)
    out = []
    for p in sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        i = p["imageinfo"][0]
        meta = {k: v.get("value", "") for k, v in i.get("extmetadata", {}).items()}
        lic = meta.get("LicenseShortName", "")
        free = re.fullmatch(r"(CC0.*|public domain|PD.*)", lic, re.I)
        if i.get("mime") != "image/jpeg" or i.get("size", 0) > MAX_BYTES or not (free or re.fullmatch(r"CC BY [\d.]+.*", lic)):
            continue
        author = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", meta.get("Artist", "")))).strip()[:50] or "Unknown"
        out.append(Photo("Wikimedia Commons", p["title"], i["thumburl"], _commons_sizes(i), f"{author} / {lic}"))
    return out[:n]


async def nasa(http: httpx.AsyncClient, query: str, n: int) -> list[Photo]:
    r = await http.get("https://images-api.nasa.gov/search", params={"q": query, "media_type": "image", "page_size": n})
    r.raise_for_status()
    out = []
    for item in r.json()["collection"]["items"][:n]:
        thumb = next((x["href"] for x in item.get("links", []) if x.get("render") == "image"), None)
        if thumb and "~" in thumb:
            base = thumb.split("~")[0].replace("http://", "https://")
            out.append(Photo("NASA", item["data"][0].get("title", query), thumb.replace("http://", "https://"),
                             [f"{base}~{s}.jpg" for s in ("large", "orig", "medium")], "NASA"))
    return out


SPACE = re.compile(r"\b(moon|mars|planet|space|satellite|astronaut|earth|sun|solar|galaxy|nebula|star|comet|rocket|orbit\w*|eclipse)\b", re.I)


SMALL = {"a", "an", "the", "in", "on", "of", "at", "with", "and", "up", "close"}


def shorter(query: str) -> list[str]:
    """The query, then looser ones: photo archives match every word, so long queries find little."""
    w = [x for x in query.split() if x.lower() not in SMALL]
    out = [query] + ([" ".join(w[:2]), " ".join(w[-2:])] if len(w) > 2 else [])
    return list(dict.fromkeys(out))


async def search(http: httpx.AsyncClient, query: str, n: int = 6) -> tuple[list[Photo], list[str]]:
    """Up to `n` photos, mixed from all sources, and what went wrong on the way."""
    found, problems = {}, []
    for q in shorter(query):
        photos, bad = await _search(http, q, n)
        found |= {p.thumb: p for p in photos if p.thumb not in found}
        problems += [b for b in bad if b not in problems]
        if len(found) >= 4:
            break
    return list(found.values())[:n], problems


async def _search(http: httpx.AsyncClient, query: str, n: int) -> tuple[list[Photo], list[str]]:
    use = [pexels, openverse, commons] + ([nasa] if SPACE.search(query) else [])
    got = await asyncio.gather(*(f(http, query, n) for f in use), return_exceptions=True)
    problems = [f"{f.__name__}: {type(g).__name__} {str(g)[:120]}" for f, g in zip(use, got) if isinstance(g, Exception)]
    lists = [g for g in got if not isinstance(g, BaseException)]
    mixed = [x[k] for k in range(n) for x in lists if k < len(x)]
    return mixed[:n], problems


_wikimedia = asyncio.Semaphore(2)


async def download(http: httpx.AsyncClient, url: str) -> bytes:
    if "upload.wikimedia.org" not in url:
        return await _download(http, url)
    async with _wikimedia:
        try:
            return await _download(http, url)
        except httpx.HTTPStatusError as e:
            after = e.response.headers.get("retry-after", "")
            wait = int(after) if after.isdigit() else 5
            if e.response.status_code != 429 or wait > PATIENCE:
                raise
            await asyncio.sleep(wait)
        return await _download(http, url)


async def _download(http: httpx.AsyncClient, url: str) -> bytes:
    async with http.stream("GET", url) as r:
        r.raise_for_status()
        if not r.headers.get("content-type", "").startswith("image/"):
            raise ValueError(f"not a picture: {r.headers.get('content-type')}")
        data = bytearray()
        async for chunk in r.aiter_bytes():
            data += chunk
            if len(data) > MAX_BYTES:
                raise ValueError("picture is too large")
        return bytes(data)
