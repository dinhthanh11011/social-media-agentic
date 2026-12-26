"""YouTube through the official Data API: OAuth for an installed app (loopback + PKCE) and a resumable upload.

The user creates the OAuth client ("Desktop app") in their own Google Cloud project; it costs nothing. An upload costs
1 unit of a separate bucket of 100 uploads a day, which resets at midnight Pacific time."""
import asyncio
import base64
import hashlib
import json
import logging
import secrets as _rand
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx

from .. import secrets
from ..workflow.errors import RetryLater
from .quota import UPLOAD_UNITS
from .base import (AccountMetrics, AccountStatus, Comment, LoginExpired, MaybeOnline, Metrics, NeedsHuman, NeedsScope, Post,
                   Published, fit, tags)

log = logging.getLogger("sma.publish")
AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
API = "https://www.googleapis.com/youtube/v3"
# Post videos; edit the channel's description, keywords and banner, and (later) reply to comments.
SCOPE = ("https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl "
         "https://www.googleapis.com/auth/yt-analytics.readonly")  # watch time; a login without it just has none
ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
RETRY = {500, 502, 503, 504}
QUOTA = {"quotaExceeded", "uploadLimitExceeded", "dailyLimitExceeded", "rateLimitExceeded", "userRateLimitExceeded"}


def client() -> dict:
    raw = secrets.get_secret("youtube_client")
    if not raw:
        raise NeedsHuman("connect YouTube first: add the OAuth client of your Google Cloud project in Settings")
    d = json.loads(raw)
    return d.get("installed") or d.get("web") or d  # the file Google offers to download wraps it


def authorize_url(client_id: str, redirect_uri: str, state: str) -> tuple[str, str]:
    verifier = _rand.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    q = {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPE,
         "code_challenge": challenge, "code_challenge_method": "S256", "state": state, "access_type": "offline",
         "prompt": "consent"}
    return f"{AUTH}?{urlencode(q)}", verifier


async def exchange(http: httpx.AsyncClient, code: str, verifier: str, redirect_uri: str) -> dict:
    c = client()
    r = await http.post(TOKEN, data={"client_id": c["client_id"], "client_secret": c.get("client_secret", ""), "code": code,
                                     "code_verifier": verifier, "grant_type": "authorization_code", "redirect_uri": redirect_uri})
    if r.status_code != 200:
        raise RuntimeError(f"Google refused the sign-in: {r.text[:300]}")
    d = r.json()
    return {"refresh_token": d["refresh_token"], "access_token": d["access_token"], "expires_at": time.time() + d["expires_in"],
            "scope": d.get("scope", "")}


class CommentsOff(Exception):
    """The video does not take comments (private, or turned off)."""


def _when(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def keyword_text(words: list[str]) -> str:
    """YouTube keeps channel keywords as one string: a phrase with a space goes in quotes."""
    return " ".join(f'"{w}"' if " " in w else w for w in (w.strip().replace('"', "") for w in words) if w)


def next_reset(now: datetime | None = None) -> datetime:
    """Five minutes after the next midnight in California, when the daily quota comes back."""
    pt = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo("America/Los_Angeles"))
    day = (pt + timedelta(days=1)).date()
    return datetime(day.year, day.month, day.day, 0, 5, tzinfo=ZoneInfo("America/Los_Angeles")).astimezone(timezone.utc)


class YouTubeAdapter:
    key = "youtube"
    formats = ["16x9", "9x16"]  # a wide video first; vertical (up to three minutes) becomes a Short

    def __init__(self, privacy: str = "private", transport: httpx.AsyncBaseTransport | None = None,
                 chunk: int = 8 * 1024 * 1024, backoff: float = 2.0, quota=None):
        self.privacy, self.transport, self.chunk, self.backoff = privacy, transport, chunk, backoff
        self.quota = quota  # a QuotaBook; without one (tests, the command line) nothing is counted

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=self.transport, timeout=httpx.Timeout(60, connect=15))

    async def _access(self, http: httpx.AsyncClient, account_id: int, renew: bool = False) -> str:
        raw = secrets.get_account_token(account_id)
        if not raw:
            raise NeedsHuman("this account is not connected to YouTube: sign in from Settings")
        tok = json.loads(raw)
        if not renew and tok.get("access_token") and tok.get("expires_at", 0) > time.time() + 60:
            return tok["access_token"]
        c = client()
        r = await http.post(TOKEN, data={"client_id": c["client_id"], "client_secret": c.get("client_secret", ""),
                                         "grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
        if r.status_code == 400 and "invalid_grant" in r.text:
            raise LoginExpired("the YouTube login expired or was revoked: sign in again from Settings")
        r.raise_for_status()
        d = r.json()
        tok |= {"access_token": d["access_token"], "expires_at": time.time() + d["expires_in"]}
        secrets.set_account_token(account_id, json.dumps(tok))
        return tok["access_token"]

    async def check(self, account_id: int) -> AccountStatus:
        try:
            async with self._http() as http:
                await self._access(http, account_id)
            granted = set(json.loads(secrets.get_account_token(account_id) or "{}").get("scope", "").split())
            needed = {s for s in SCOPE.split() if not s.endswith("yt-analytics.readonly")}  # watch time is a bonus
            if granted and needed - granted:
                return AccountStatus(ok=False, message="Sign in again to allow reading statistics and answering comments")
            return AccountStatus(ok=True, message="connected")
        except NeedsHuman as e:
            return AccountStatus(ok=False, message=str(e))

    def _metadata(self, post: Post) -> dict:
        shorts = post.format == "9x16" and not any(h.lstrip("#").lower() == "shorts" for h in post.hashtags)
        tail = tags([*post.hashtags, *(["Shorts"] if shorts else [])])  # #Shorts helps a vertical video into the Shorts shelf
        desc = fit(post.youtube_description or post.caption, [*post.credits, tail], 5000)
        return {"snippet": {"title": (post.youtube_title or post.title)[:100], "description": desc, "categoryId": "27",
                            "tags": [h.lstrip("#") for h in post.hashtags][:30]},
                "status": {"privacyStatus": post.options.get("youtube_privacy", self.privacy), "selfDeclaredMadeForKids": False,
                           "containsSyntheticMedia": True}}  # the AI label is always on

    async def publish(self, post: Post, files: dict[str, Path]) -> Published:
        path = files[post.format]
        total = path.stat().st_size
        async with self._http() as http:
            auth = {"Authorization": f"Bearer {await self._access(http, post.account_id)}"}
            r = await http.post(UPLOAD, params={"uploadType": "resumable", "part": "snippet,status"},
                                headers=auth | {"X-Upload-Content-Length": str(total), "X-Upload-Content-Type": "video/mp4"},
                                json=self._metadata(post))
            self._raise(r)
            if self.quota:
                self.quota.add(post.account_id, UPLOAD_UNITS)
            session = r.headers["Location"]
            try:
                return await self._send(http, auth, session, path, total, post.format,
                                        renew=lambda: self._access(http, post.account_id, renew=True))
            except (RetryLater, NeedsHuman):
                raise
            except Exception as e:  # noqa: BLE001 - Google holds part or all of the video: a new upload may make two
                raise MaybeOnline(f"the upload to YouTube broke off ({type(e).__name__}: {e})"[:500]) from e

    async def _status(self, http: httpx.AsyncClient, auth: dict, session: str, total: int) -> httpx.Response:
        """Ask Google how much of the upload it holds; the question is retried like the chunks are."""
        for tries in range(1, 8):
            try:
                q = await http.put(session, headers=auth | {"Content-Range": f"bytes */{total}"})
                if q.status_code not in RETRY:
                    return q
            except httpx.TransportError:
                pass
            await asyncio.sleep(self.backoff * 2 ** (tries - 1))
        raise RuntimeError("Google did not say how much of the upload it holds")

    async def _send(self, http: httpx.AsyncClient, auth: dict, session: str, path: Path, total: int, fmt: str,
                    renew=None) -> Published:
        done, tries, renewed = 0, 0, False
        with path.open("rb") as f:
            while True:
                try:
                    f.seek(done)
                    part = f.read(self.chunk)
                    last = done + len(part) - 1
                    r = await http.put(session, content=part, headers=auth | {"Content-Range": f"bytes {done}-{last}/{total}"})
                    if r.status_code in RETRY:
                        raise httpx.TransportError(f"Google answered {r.status_code}")
                except httpx.TransportError:
                    tries += 1
                    if tries > 6:
                        raise RuntimeError("the upload kept breaking off") from None
                    await asyncio.sleep(self.backoff * 2 ** (tries - 1))
                    r = await self._status(http, auth, session, total)
                if r.status_code == 401 and renew and not renewed:  # the hour-long access token ran out mid-upload
                    renewed = True
                    auth = {"Authorization": f"Bearer {await renew()}"}
                    r = await self._status(http, auth, session, total)
                if r.status_code in (200, 201):
                    vid = r.json()["id"]
                    return Published(id=vid, url=f"https://www.youtube.com/shorts/{vid}" if fmt == "9x16"
                                     else f"https://www.youtube.com/watch?v={vid}")
                if r.status_code == 308:
                    rng = r.headers.get("Range")
                    new = int(rng.split("-")[1]) + 1 if rng else 0
                    if new > done:
                        tries = 0
                    done = new
                    continue
                self._raise(r)

    async def _read(self, http: httpx.AsyncClient, account_id: int, auth: dict, path: str, params: dict) -> dict:
        """One Data API read of one unit, if the day's quota leaves room for uploads."""
        if self.quota and not self.quota.may_read(account_id, 1):
            raise RetryLater(next_reset(), "keeping the rest of today's YouTube quota for uploads")
        r = await http.get(f"{API}/{path}", params=params, headers=auth)
        if self.quota:
            self.quota.add(account_id, 1)
        if r.status_code == 403 and "insufficient" in r.text.lower():
            raise NeedsScope("this YouTube login does not allow reading statistics and comments: sign in again from Settings")
        if r.status_code == 403 and "commentsDisabled" in r.text:
            raise CommentsOff()
        self._raise(r)
        return r.json()

    async def post_metrics(self, account_id: int, platform_post_ids: list[str]) -> dict[str, Metrics]:
        out: dict[str, Metrics] = {}
        async with self._http() as http:
            auth = {"Authorization": f"Bearer {await self._access(http, account_id)}"}
            for i in range(0, len(platform_post_ids), 50):
                d = await self._read(http, account_id, auth, "videos",
                                     {"part": "statistics", "id": ",".join(platform_post_ids[i:i + 50]), "maxResults": 50})
                for v in d.get("items", []):
                    st = v.get("statistics", {})
                    out[v["id"]] = Metrics(views=int(st.get("viewCount", 0)), likes=int(st.get("likeCount", 0)),
                                           comments=int(st.get("commentCount", 0)))
            for vid, (minutes, avg) in (await self._watch_time(http, auth, list(out))).items():
                out[vid].watch_time_s, out[vid].avg_view_s = minutes * 60, avg
        return out

    async def _watch_time(self, http: httpx.AsyncClient, auth: dict, ids: list[str]) -> dict[str, tuple[float, float]]:
        """Minutes watched and average view seconds from YouTube Analytics; nothing when the login or project lacks it."""
        if not ids:
            return {}
        today = datetime.now(timezone.utc).date()
        try:
            r = await http.get(ANALYTICS, headers=auth, params={
                "ids": "channel==MINE", "startDate": (today - timedelta(days=365)).isoformat(), "endDate": today.isoformat(),
                "metrics": "estimatedMinutesWatched,averageViewDuration", "dimensions": "video",
                "filters": "video==" + ",".join(ids[:500])})
            if r.status_code != 200:
                log.info("no watch time from YouTube Analytics (%s)", r.status_code)
                return {}
            cols = [c["name"] for c in r.json().get("columnHeaders", [])]
            return {row[cols.index("video")]: (float(row[cols.index("estimatedMinutesWatched")]),
                                               float(row[cols.index("averageViewDuration")])) for row in r.json().get("rows", [])}
        except (httpx.HTTPError, ValueError, KeyError):
            return {}

    async def account_metrics(self, account_id: int) -> AccountMetrics:
        async with self._http() as http:
            auth = {"Authorization": f"Bearer {await self._access(http, account_id)}"}
            d = await self._read(http, account_id, auth, "channels", {"part": "statistics", "mine": "true"})
        me = (d.get("items") or [{}])[0]
        st = me.get("statistics", {})
        return AccountMetrics(followers=int(st.get("subscriberCount", 0)), views=int(st.get("viewCount", 0)), user_id=me.get("id"))

    async def fetch_comments(self, account_id: int, platform_post_ids: list[str], since: str | None) -> list[Comment]:
        """New top-level comments, newest first per video; stops at ones already seen."""
        out: list[Comment] = []
        seen = _when(since) if since else None
        async with self._http() as http:
            auth = {"Authorization": f"Bearer {await self._access(http, account_id)}"}
            for vid in platform_post_ids:
                try:
                    d = await self._read(http, account_id, auth, "commentThreads",
                                         {"part": "snippet", "videoId": vid, "order": "time", "maxResults": 50, "textFormat": "plainText"})
                except CommentsOff:
                    continue  # a private video, or comments turned off: nothing to answer
                for t in d.get("items", []):
                    top = t["snippet"]["topLevelComment"]
                    sn = top["snippet"]
                    if seen and _when(sn["publishedAt"]) <= seen:
                        break  # newest first: the rest were read before
                    out.append(Comment(platform_comment_id=top["id"], platform_post_id=t["snippet"].get("videoId", vid),
                                       author_id=(sn.get("authorChannelId") or {}).get("value", ""),
                                       author_name=sn.get("authorDisplayName", ""), text=sn.get("textOriginal", ""),
                                       published_at=sn["publishedAt"]))
        return out

    async def reply(self, account_id: int, comment: Comment, text: str) -> str:
        if self.quota and not self.quota.may_read(account_id, 50):  # a reply costs 50 units; uploads keep their share
            raise RetryLater(next_reset(), "keeping the rest of today's YouTube quota for uploads")
        async with self._http() as http:
            auth = {"Authorization": f"Bearer {await self._access(http, account_id)}"}
            r = await http.post(f"{API}/comments", params={"part": "snippet"}, headers=auth,
                                json={"snippet": {"parentId": comment.platform_comment_id, "textOriginal": text}})
        if self.quota:
            self.quota.add(account_id, 50)
        if r.status_code == 403 and "insufficient" in r.text.lower():
            raise NeedsScope("this YouTube login does not allow replying to comments: sign in again from Settings")
        self._raise(r)
        return r.json()["id"]

    async def set_branding(self, account_id: int, *, description: str, keywords: list[str] = (),
                           language: str | None = None, banner: Path | None = None) -> str:
        """Fill in the channel's About text, search keywords and banner, so people find it. Returns the channel id."""
        async with self._http() as http:
            auth = {"Authorization": f"Bearer {await self._access(http, account_id)}"}
            url = None
            if banner:
                r = await http.post(f"{UPLOAD.rsplit('/', 1)[0]}/channelBanners/insert", params={"uploadType": "media"},
                                    headers=auth | {"Content-Type": "image/png" if banner.suffix.lower() == ".png" else "image/jpeg"},
                                    content=banner.read_bytes())
                self._raise_channel(r)
                url = r.json()["url"]
            r = await http.get(f"{API}/channels", params={"part": "brandingSettings", "mine": "true"}, headers=auth)
            self._raise_channel(r)
            me = r.json()["items"][0]
            b = me.get("brandingSettings", {})  # the update replaces the whole part: start from what is there
            b["channel"] = b.get("channel", {}) | {"description": description[:1000]} \
                | ({"keywords": keyword_text(list(keywords))[:500]} if keywords else {}) \
                | ({"defaultLanguage": language} if language else {})
            if url:
                b["image"] = b.get("image", {}) | {"bannerExternalUrl": url}
            r = await http.put(f"{API}/channels", params={"part": "brandingSettings"}, headers=auth,
                               json={"id": me["id"], "brandingSettings": b})
            self._raise_channel(r)
            return me["id"]

    def _raise_channel(self, r: httpx.Response) -> None:
        if r.status_code == 403 and "insufficient" in r.text.lower():
            raise NeedsHuman("this YouTube login may only post videos: sign in again from Settings to let the app edit the channel")
        self._raise(r)

    @staticmethod
    def _raise(r: httpx.Response) -> None:
        if r.status_code < 300:
            return
        try:
            err = r.json()["error"]
            reasons = {e.get("reason") for e in err.get("errors", [])}
            msg = err.get("message", "")
        except (ValueError, KeyError, TypeError):
            reasons, msg = set(), r.text[:300]
        if reasons & QUOTA:
            raise RetryLater(next_reset(), f"YouTube's daily upload limit is used up ({', '.join(reasons & QUOTA)})")
        if r.status_code == 401:
            raise LoginExpired("YouTube did not accept the login: sign in again from Settings")
        raise RuntimeError(f"YouTube answered {r.status_code}: {msg or ', '.join(filter(None, reasons))}")


async def sign_in(account_id: int, open_url, transport: httpx.AsyncBaseTransport | None = None,
                  timeout: float = 300) -> None:
    from .oauth import receive_code
    c = client()
    code, verifier, redirect = await receive_code(lambda r, st: authorize_url(c["client_id"], r, st), open_url, timeout=timeout)
    async with httpx.AsyncClient(transport=transport, timeout=30) as http:
        tok = await exchange(http, code, verifier, redirect)
    secrets.set_account_token(account_id, json.dumps(tok))
