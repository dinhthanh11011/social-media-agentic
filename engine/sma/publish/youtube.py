"""YouTube through the official Data API: OAuth for an installed app (loopback + PKCE) and a resumable upload.

The user creates the OAuth client ("Desktop app") in their own Google Cloud project; it costs nothing. An upload costs
1 unit of a separate bucket of 100 uploads a day, which resets at midnight Pacific time."""
import asyncio
import base64
import hashlib
import json
import secrets as _rand
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx

from .. import secrets
from ..workflow.errors import RetryLater
from .base import AccountStatus, NeedsHuman, Post, Published, tags

AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"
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
    return {"refresh_token": d["refresh_token"], "access_token": d["access_token"], "expires_at": time.time() + d["expires_in"]}


def next_reset(now: datetime | None = None) -> datetime:
    """Five minutes after the next midnight in California, when the daily quota comes back."""
    pt = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo("America/Los_Angeles"))
    day = (pt + timedelta(days=1)).date()
    return datetime(day.year, day.month, day.day, 0, 5, tzinfo=ZoneInfo("America/Los_Angeles")).astimezone(timezone.utc)


class YouTubeAdapter:
    key = "youtube"
    formats = ["9x16", "16x9"]  # vertical and up to three minutes: a Short

    def __init__(self, privacy: str = "private", transport: httpx.AsyncBaseTransport | None = None,
                 chunk: int = 8 * 1024 * 1024, backoff: float = 2.0):
        self.privacy, self.transport, self.chunk, self.backoff = privacy, transport, chunk, backoff

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=self.transport, timeout=httpx.Timeout(60, connect=15))

    async def _access(self, http: httpx.AsyncClient, account_id: int) -> str:
        raw = secrets.get_account_token(account_id)
        if not raw:
            raise NeedsHuman("this account is not connected to YouTube: sign in from Settings")
        tok = json.loads(raw)
        if tok.get("access_token") and tok.get("expires_at", 0) > time.time() + 60:
            return tok["access_token"]
        c = client()
        r = await http.post(TOKEN, data={"client_id": c["client_id"], "client_secret": c.get("client_secret", ""),
                                         "grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
        if r.status_code == 400 and "invalid_grant" in r.text:
            raise NeedsHuman("the YouTube login expired or was revoked: sign in again from Settings")
        r.raise_for_status()
        d = r.json()
        tok |= {"access_token": d["access_token"], "expires_at": time.time() + d["expires_in"]}
        secrets.set_account_token(account_id, json.dumps(tok))
        return tok["access_token"]

    async def check(self, account_id: int) -> AccountStatus:
        try:
            async with self._http() as http:
                await self._access(http, account_id)
            return AccountStatus(ok=True, message="connected")
        except NeedsHuman as e:
            return AccountStatus(ok=False, message=str(e))

    def _metadata(self, post: Post) -> dict:
        desc = "\n\n".join(x for x in [post.youtube_description or post.caption, tags(post.hashtags)] if x)
        return {"snippet": {"title": post.title[:100], "description": desc[:5000], "categoryId": "27",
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
            session = r.headers["Location"]
            done, tries = 0, 0
            with path.open("rb") as f:
                while True:
                    try:
                        f.seek(done)
                        part = f.read(self.chunk)
                        last = done + len(part) - 1
                        r = await http.put(session, content=part,
                                           headers=auth | {"Content-Range": f"bytes {done}-{last}/{total}"})
                        if r.status_code in RETRY:
                            raise httpx.TransportError(f"Google answered {r.status_code}")
                    except httpx.TransportError:
                        tries += 1
                        if tries > 6:
                            raise RuntimeError("the upload kept breaking off; it will not be retried on its own") from None
                        await asyncio.sleep(self.backoff * 2 ** (tries - 1))
                        q = await http.put(session, headers=auth | {"Content-Range": f"bytes */{total}"})
                        if q.status_code in (200, 201):
                            r = q
                        elif q.status_code == 308:
                            rng = q.headers.get("Range")
                            done = int(rng.split("-")[1]) + 1 if rng else 0
                            continue
                        else:
                            self._raise(q)
                    if r.status_code in (200, 201):
                        vid = r.json()["id"]
                        short = post.format == "9x16"
                        return Published(id=vid, url=f"https://www.youtube.com/shorts/{vid}" if short
                                         else f"https://www.youtube.com/watch?v={vid}")
                    if r.status_code == 308:
                        rng = r.headers.get("Range")
                        done = int(rng.split("-")[1]) + 1 if rng else 0
                        tries = 0
                        continue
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
            raise NeedsHuman("YouTube did not accept the login: sign in again from Settings")
        raise RuntimeError(f"YouTube answered {r.status_code}: {msg or ', '.join(filter(None, reasons))}")


DONE_PAGE = (b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n\r\n"
             b"<!doctype html><title>Social Agentic</title><body style='font:16px system-ui;padding:40px'>"
             b"<h2>Signed in.</h2><p>You can close this tab and go back to Studio.</p></body>")


async def sign_in(account_id: int, open_url, transport: httpx.AsyncBaseTransport | None = None,
                  timeout: float = 300) -> None:
    """Sign one account in: a one-time server on 127.0.0.1 receives Google's redirect with the code (RFC 8252)."""
    from urllib.parse import parse_qs, urlparse
    c = client()
    state = _rand.token_urlsafe(24)
    got: asyncio.Future = asyncio.get_running_loop().create_future()

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = (await reader.readline()).decode(errors="replace")
            while (await reader.readline()) not in (b"\r\n", b"\n", b""):
                pass
            q = parse_qs(urlparse(line.split(" ")[1] if " " in line else "/").query)
            writer.write(DONE_PAGE)
            await writer.drain()
            if not got.done() and ("code" in q or "error" in q):
                got.set_result(q)
        finally:
            writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    redirect = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    url, verifier = authorize_url(c["client_id"], redirect, state)
    try:
        opener = asyncio.ensure_future(open_url(url))
        q = await asyncio.wait_for(got, timeout)
        await opener
    finally:
        server.close()
    if q.get("state", [""])[0] != state:
        raise RuntimeError("the sign-in came back with a different state: it was not started here, so it was ignored")
    if "error" in q:
        raise RuntimeError(f"Google sign-in was cancelled: {q['error'][0]}")
    async with httpx.AsyncClient(transport=transport, timeout=30) as http:
        tok = await exchange(http, q["code"][0], verifier, redirect)
    secrets.set_account_token(account_id, json.dumps(tok))
