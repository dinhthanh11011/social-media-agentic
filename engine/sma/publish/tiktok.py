"""TikTok through the official Content Posting API.

Two ways, both free:
- "inbox" (scope video.upload): the video lands in the creator's TikTok inbox and a person finishes the post in the app.
  The API takes no caption on this path, so the caption also waits in a folder, ready to paste.
- "direct" (scope video.publish): posted with its caption and TikTok's AI-generated label (`is_aigc`). Until TikTok audits
  the app, such posts are only visible to the account itself (SELF_ONLY)."""
import asyncio
import hashlib
import json
import secrets as _rand
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import httpx

from .. import secrets
from ..workflow.errors import RetryLater
from .base import (AccountMetrics, AccountStatus, LoginExpired, MaybeOnline, Metrics, NeedsHuman, NeedsScope, Post, Published,
                   fit, tags)
from .folder import FolderAdapter

AUTH = "https://www.tiktok.com/v2/auth/authorize/"
API = "https://open.tiktokapis.com"
SCOPES = "user.info.basic,video.upload,video.publish,user.info.stats,video.list"  # posting, then reading numbers
CHUNK = 10 * 1024 * 1024  # TikTok allows 5 to 64 MB a chunk
MIN_CHUNK = 5 * 1024 * 1024
LIMITS = {"rate_limit_exceeded", "spam_risk_too_many_posts", "spam_risk_too_many_pending_share", "reached_active_user_cap"}
LOGIN = {"access_token_invalid", "scope_not_authorized"}
ASK = {  # refusals a person has to settle; posting again would only be refused again
    "unaudited_client_can_only_post_to_private_accounts":
        "TikTok allows this app to post only to a private account until TikTok audits it: post from the inbox, or set the account to private",
    "privacy_level_option_mismatch": "TikTok refused the privacy setting: choose another TikTok privacy in Settings",
}
INBOX_NOTE = ("Sent to the TikTok inbox: open TikTok, finish the post there, paste the caption below "
              "and turn on the AI-generated content label.")


def client() -> dict:
    raw = secrets.get_secret("tiktok_client")
    if not raw:
        raise NeedsHuman("connect TikTok first: add the client key and secret of your TikTok developer app in Settings")
    return json.loads(raw)


# TikTok checks the redirect address exactly: this one is registered in the app's Login Kit (Desktop).
REDIRECT_PORT = 47651
REDIRECT = f"http://127.0.0.1:{REDIRECT_PORT}/callback/"


def authorize_url(client_key: str, redirect_uri: str, state: str) -> tuple[str, str]:
    verifier = _rand.token_urlsafe(64)[:96]
    challenge = hashlib.sha256(verifier.encode()).hexdigest()  # TikTok's desktop guide asks for hex, not base64url
    q = {"client_key": client_key, "scope": SCOPES, "response_type": "code", "redirect_uri": redirect_uri, "state": state,
         "code_challenge": challenge, "code_challenge_method": "S256"}
    return f"{AUTH}?{urlencode(q)}", verifier


def chunks(size: int) -> tuple[int, int]:
    """(chunk_size, total_chunk_count) by TikTok's rules: the last chunk takes the trailing bytes."""
    if size < MIN_CHUNK:
        return size, 1
    chunk = min(CHUNK, size)
    count = size // chunk
    return (size, 1) if count == 1 else (chunk, count)  # one chunk must be the whole file


async def sign_in(account_id: int, open_url, transport: httpx.AsyncBaseTransport | None = None, timeout: float = 300) -> None:
    from .oauth import receive_code
    c = client()
    code, verifier, redirect = await receive_code(lambda r, st: authorize_url(c["client_key"], r, st), open_url,
                                                  path="/callback/", timeout=timeout,
                                                  port=REDIRECT_PORT)
    async with httpx.AsyncClient(transport=transport, timeout=30) as http:
        r = await http.post(f"{API}/v2/oauth/token/", data={
            "client_key": c["client_key"], "client_secret": c.get("client_secret", ""), "code": code,
            "grant_type": "authorization_code", "redirect_uri": redirect, "code_verifier": verifier})
    d = r.json()
    if r.status_code != 200 or "access_token" not in d:
        raise RuntimeError(f"TikTok refused the sign-in: {d.get('error_description') or d.get('error') or r.text[:200]}")
    secrets.set_account_token(account_id, json.dumps(_token(d)))


def _token(d: dict) -> dict:
    return {"access_token": d["access_token"], "refresh_token": d["refresh_token"], "expires_at": time.time() + d["expires_in"],
            "refresh_expires_at": time.time() + d.get("refresh_expires_in", 0), "open_id": d.get("open_id", ""),
            "scope": d.get("scope", "")}  # what the person allowed: a later version may ask for more


_LOCKS: dict[tuple[int, int], asyncio.Lock] = {}


class TikTokAdapter:
    key = "tiktok"
    formats = ["9x16"]

    def __init__(self, mode: str = "inbox", transport: httpx.AsyncBaseTransport | None = None, folder_root: Path | None = None):
        self.mode, self.transport, self.folder = mode, transport, FolderAdapter(folder_root)

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=self.transport, timeout=httpx.Timeout(120, connect=15))

    async def _access(self, http: httpx.AsyncClient, account_id: int) -> str:
        # TikTok rotates the refresh token on every use: two refreshes at once would leave one with a dead token.
        async with _LOCKS.setdefault((id(asyncio.get_running_loop()), account_id), asyncio.Lock()):
            return await self._access_locked(http, account_id)

    async def _access_locked(self, http: httpx.AsyncClient, account_id: int) -> str:
        raw = secrets.get_account_token(account_id)
        if not raw:
            raise NeedsHuman("this account is not connected to TikTok: sign in from Settings")
        tok = json.loads(raw)
        if tok.get("access_token") and tok.get("expires_at", 0) > time.time() + 60:
            return tok["access_token"]
        c = client()
        r = await http.post(f"{API}/v2/oauth/token/", data={"client_key": c["client_key"], "client_secret": c.get("client_secret", ""),
                                                            "grant_type": "refresh_token", "refresh_token": tok["refresh_token"]})
        d = r.json() if r.content else {}
        if r.status_code != 200 or "access_token" not in d:
            raise LoginExpired(f"the TikTok login expired ({d.get('error', r.status_code)}): sign in again from Settings")
        tok |= _token(d)  # TikTok rotates the refresh token: the old one stops working now
        secrets.set_account_token(account_id, json.dumps(tok))
        return tok["access_token"]

    async def check(self, account_id: int) -> AccountStatus:
        try:
            async with self._http() as http:
                await self._access(http, account_id)
            granted = set(filter(None, json.loads(secrets.get_account_token(account_id) or "{}").get("scope", "").split(",")))
            if granted and (missing := set(SCOPES.split(",")) - granted):
                return AccountStatus(ok=False, message=f"Sign in again to allow {', '.join(sorted(missing))}")
            return AccountStatus(ok=True, message="connected", private_only=self.mode == "direct")
        except NeedsHuman as e:
            return AccountStatus(ok=False, message=str(e))

    @staticmethod
    def _raise(r: httpx.Response) -> dict:
        try:
            body = r.json()
        except ValueError:
            body = {}
        err = (body.get("error") or {})
        code = err.get("code", "ok") if r.status_code < 300 else err.get("code") or str(r.status_code)
        if code == "ok":
            return body.get("data") or {}
        if code in LOGIN or r.status_code == 401:
            raise LoginExpired(f"TikTok did not accept the login ({code}): sign in again from Settings")
        if code in ASK:
            raise NeedsHuman(ASK[code])
        if code in LIMITS or r.status_code == 429:
            later = datetime.now(timezone.utc) + (timedelta(minutes=2) if code == "rate_limit_exceeded" else timedelta(hours=6))
            raise RetryLater(later, f"TikTok's limit: {code}")
        raise RuntimeError(f"TikTok answered {r.status_code} {code}: {err.get('message', '')}"[:500])

    async def _read(self, http: httpx.AsyncClient, req) -> dict:
        r = await req
        if "scope_not_authorized" in r.text:
            raise NeedsScope("this TikTok login does not allow reading statistics: sign in again from Settings")
        return self._raise(r)

    async def _video_id(self, http: httpx.AsyncClient, auth: dict, publish_id: str) -> str | None:
        """A post sent through the API is known by its publish id; the video id comes once it is public."""
        d = await self._read(http, http.post(f"{API}/v2/post/publish/status/fetch/", headers=auth,
                                             json={"publish_id": publish_id}))
        ids = d.get("publicaly_available_post_id") or []  # TikTok's own spelling
        return str(ids[0]) if ids else None

    async def post_metrics(self, account_id: int, platform_post_ids: list[str]) -> dict[str, Metrics]:
        async with self._http() as http:
            auth = {"Authorization": f"Bearer {await self._access(http, account_id)}"}
            video_of = {}
            for pid in platform_post_ids:
                vid = pid if pid.isdigit() else await self._video_id(http, auth, pid)
                if vid:
                    video_of[vid] = pid
            out: dict[str, Metrics] = {}
            ids = list(video_of)
            for i in range(0, len(ids), 20):  # TikTok takes at most 20 ids a call
                d = await self._read(http, http.post(
                    f"{API}/v2/video/query/", headers=auth, params={"fields": "id,view_count,like_count,comment_count,share_count"},
                    json={"filters": {"video_ids": ids[i:i + 20]}}))
                for v in d.get("videos", []):
                    if (pid := video_of.get(str(v.get("id")))) is not None:
                        out[pid] = Metrics(views=v.get("view_count", 0), likes=v.get("like_count", 0),
                                           comments=v.get("comment_count", 0), shares=v.get("share_count", 0))
        return out

    async def account_metrics(self, account_id: int) -> AccountMetrics:
        async with self._http() as http:
            auth = {"Authorization": f"Bearer {await self._access(http, account_id)}"}
            d = await self._read(http, http.get(f"{API}/v2/user/info/", headers=auth,
                                                params={"fields": "follower_count,likes_count,video_count"}))
        return AccountMetrics(followers=d.get("user", {}).get("follower_count", 0))

    async def publish(self, post: Post, files: dict[str, Path]) -> Published:
        path = files[post.format]
        size = path.stat().st_size
        chunk, count = chunks(size)
        source = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}
        text = fit(post.caption, [*post.credits, tags(post.hashtags)], 2200)
        mode = post.options.get("tiktok_mode", self.mode)
        async with self._http() as http:
            auth = {"Authorization": f"Bearer {await self._access(http, post.account_id)}",
                    "Content-Type": "application/json; charset=UTF-8"}
            if mode == "direct":
                info = self._raise(await http.post(f"{API}/v2/post/publish/creator_info/query/", headers=auth))
                allowed = info.get("privacy_level_options") or ["SELF_ONLY"]
                wanted = post.options.get("tiktok_privacy", "SELF_ONLY")
                body = {"post_info": {"title": text, "privacy_level": wanted if wanted in allowed else allowed[-1],
                                      "disable_comment": False, "disable_duet": False, "disable_stitch": False,
                                      "brand_content_toggle": False, "brand_organic_toggle": False,
                                      "is_aigc": True},  # the AI label is always on
                        "source_info": source}
                url = f"{API}/v2/post/publish/video/init/"
            else:
                body, url = {"source_info": source}, f"{API}/v2/post/publish/inbox/video/init/"
            data = self._raise(await http.post(url, headers=auth, json=body))
            upload, publish_id = data["upload_url"], data["publish_id"]
            try:
                await self._send(http, upload, path, size, chunk, count)
            except Exception as e:  # noqa: BLE001 - TikTok accepted the upload: trying again may post it twice
                raise MaybeOnline(f"the upload to TikTok broke off ({type(e).__name__}: {e})"[:500]) from e
        if mode == "direct":
            return Published(id=publish_id, url="")
        # The inbox takes no caption: leave the text with the video for the person who finishes the post.
        note = Post(**{**post.__dict__, "caption": f"{INBOX_NOTE}\n\n{post.caption}"})
        try:
            folder = await self.folder.publish(note, files)
        except Exception as e:  # noqa: BLE001 - the video is already in the inbox
            raise MaybeOnline(f"the video is in the TikTok inbox, but its text could not be written ({e})"[:500]) from e
        return Published(id=publish_id, url=folder.url)

    @staticmethod
    async def _send(http: httpx.AsyncClient, upload: str, path: Path, size: int, chunk: int, count: int) -> None:
        with path.open("rb") as f:
            for i in range(count):
                start = i * chunk
                end = size - 1 if i == count - 1 else start + chunk - 1
                f.seek(start)
                part = f.read(end - start + 1)
                r = await http.put(upload, content=part, headers={"Content-Type": "video/mp4",
                                                                   "Content-Range": f"bytes {start}-{end}/{size}"})
                if r.status_code not in (201, 206):
                    raise RuntimeError(f"TikTok stopped the upload at byte {start} ({r.status_code})")
