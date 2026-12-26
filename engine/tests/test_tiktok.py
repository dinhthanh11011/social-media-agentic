import hashlib
import json
import time
from pathlib import Path

import httpx
import pytest

from sma import secrets
from sma.publish import tiktok
from sma.publish.base import LoginExpired, NeedsHuman, Post
from sma.workflow.errors import RetryLater

API = "https://open.tiktokapis.com"
UPLOAD = "https://open-upload.tiktokapis.com/video/?upload_id=1&upload_token=t"
MB = 1024 * 1024


@pytest.fixture
def connected():
    secrets.set_secret("tiktok_client", json.dumps({"client_key": "ck", "client_secret": "cs"}))
    secrets.set_account_token(9, json.dumps({"refresh_token": "r1", "access_token": "a1", "expires_at": time.time() + 3600}))


def clip(tmp_path, size) -> Path:
    p = tmp_path / "v.mp4"
    p.write_bytes(b"\0" * size)
    return p


def post(**k) -> Post:
    return Post(**({"id": 4, "content_id": 2, "account_id": 9, "title": "Why is ice slippery?", "caption": "Ice melts.\nMusic: M",
                    "hashtags": ["#ice"], "format": "9x16"} | k))


class TikTok:
    def __init__(self, init_error=None, refresh_error=False, privacy=("PUBLIC_TO_EVERYONE", "SELF_ONLY")):
        self.calls, self.chunks, self.init = [], [], None
        self.init_error, self.refresh_error, self.privacy = init_error, refresh_error, list(privacy)

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(req)
        path = req.url.path
        if path == "/v2/oauth/token/":
            if self.refresh_error:
                return httpx.Response(400, json={"error": "invalid_grant", "error_description": "refresh token is expired"})
            return httpx.Response(200, json={"access_token": "a2", "expires_in": 7200, "refresh_token": "r2",
                                             "refresh_expires_in": 15552000, "open_id": "o"})
        if path == "/v2/post/publish/creator_info/query/":
            return httpx.Response(200, json={"data": {"privacy_level_options": self.privacy, "creator_username": "why",
                                                      "max_video_post_duration_sec": 600}, "error": {"code": "ok"}})
        if path in ("/v2/post/publish/inbox/video/init/", "/v2/post/publish/video/init/"):
            if self.init_error:
                code, err = self.init_error
                return httpx.Response(code, json={"error": {"code": err, "message": err}})
            self.init = (path, json.loads(req.content))
            return httpx.Response(200, json={"data": {"publish_id": "v_inbox_file~v2.1", "upload_url": UPLOAD},
                                             "error": {"code": "ok"}})
        if str(req.url) == UPLOAD:
            self.chunks.append((req.headers["Content-Range"], len(req.content), req.headers["Content-Type"]))
            total = int(req.headers["Content-Range"].split("/")[1])
            end = int(req.headers["Content-Range"].split(" ")[1].split("/")[0].split("-")[1])
            return httpx.Response(201 if end + 1 == total else 206)
        return httpx.Response(404)


def adapter(t: TikTok, tmp_path, mode="inbox") -> tiktok.TikTokAdapter:
    return tiktok.TikTokAdapter(transport=httpx.MockTransport(t), folder_root=tmp_path / "folders", mode=mode)


async def test_inbox_upload(connected, tmp_path):
    t = TikTok()
    v = clip(tmp_path, 23 * MB + 123)
    res = await adapter(t, tmp_path).publish(post(), {"9x16": v})
    path, body = t.init
    assert path == "/v2/post/publish/inbox/video/init/" and "post_info" not in body
    src = body["source_info"]
    assert src == {"source": "FILE_UPLOAD", "video_size": 23 * MB + 123, "chunk_size": 10 * MB, "total_chunk_count": 2}
    assert [c[0] for c in t.chunks] == [f"bytes 0-{10 * MB - 1}/{23 * MB + 123}", f"bytes {10 * MB}-{23 * MB + 122}/{23 * MB + 123}"]
    assert all(c[2] == "video/mp4" for c in t.chunks)
    assert res.id == "v_inbox_file~v2.1"
    # The inbox takes no caption, so the text waits in a folder for the person who finishes the post.
    d = Path(res.url.removeprefix("file://"))
    assert "Ice melts." in (d / "post.txt").read_text() and "TikTok inbox" in (d / "post.txt").read_text()


async def test_small_video_goes_in_one_piece(connected, tmp_path):
    t = TikTok()
    await adapter(t, tmp_path).publish(post(), {"9x16": clip(tmp_path, 3 * MB)})
    assert t.init[1]["source_info"]["total_chunk_count"] == 1 and t.init[1]["source_info"]["chunk_size"] == 3 * MB
    assert len(t.chunks) == 1


async def test_ai_flag_is_sent(connected, tmp_path):
    t = TikTok(privacy=("SELF_ONLY",))  # what an app that TikTok has not audited may use
    await adapter(t, tmp_path, mode="direct").publish(post(), {"9x16": clip(tmp_path, 3 * MB)})
    path, body = t.init
    info = body["post_info"]
    assert path == "/v2/post/publish/video/init/"
    assert info["is_aigc"] is True and info["privacy_level"] == "SELF_ONLY"
    assert info["title"].startswith("Ice melts.") and "#ice" in info["title"] and "Music: M" in info["title"]
    assert info["brand_content_toggle"] is False and info["brand_organic_toggle"] is False


async def test_direct_post_uses_the_chosen_privacy_when_allowed(connected, tmp_path):
    t = TikTok()
    await adapter(t, tmp_path, mode="direct").publish(post(options={"tiktok_privacy": "PUBLIC_TO_EVERYONE"}),
                                                      {"9x16": clip(tmp_path, 3 * MB)})
    assert t.init[1]["post_info"]["privacy_level"] == "PUBLIC_TO_EVERYONE"


async def test_token_refresh_rotates_the_refresh_token(connected, tmp_path):
    secrets.set_account_token(9, json.dumps({"refresh_token": "r1", "access_token": "old", "expires_at": 0}))
    t = TikTok()
    await adapter(t, tmp_path).publish(post(), {"9x16": clip(tmp_path, 3 * MB)})
    saved = json.loads(secrets.get_account_token(9))
    assert saved["access_token"] == "a2" and saved["refresh_token"] == "r2"
    form = t.calls[0].content.decode()
    assert "client_key=ck" in form and "grant_type=refresh_token" in form


async def test_expired_login_marks_the_account(connected, tmp_path, conn):
    from sma.config.store import ConfigStore
    from sma.events import EventBus
    from sma.publish.service import PublishService
    secrets.set_account_token(9, json.dumps({"refresh_token": "dead", "access_token": "old", "expires_at": 0}))
    with pytest.raises(LoginExpired):
        await adapter(TikTok(refresh_error=True), tmp_path).publish(post(), {"9x16": clip(tmp_path, 3 * MB)})
    # Through the service: the post waits for a person and the account says it needs a new login.
    p = conn.execute("insert into platform(key, name) values ('tiktok','TikTok')").lastrowid
    a = conn.execute("insert into account(id, platform_id, handle) values (9, ?, 'why')", (p,)).lastrowid
    ch = conn.execute("insert into channel(account_id, name) values (?, 'Why?')", (a,)).lastrowid
    v = clip(tmp_path, 3 * MB)
    cid = conn.execute("insert into content(channel_id, title, videos_json, status) values (?, 't', ?, 'scheduled')",
                       (ch, json.dumps({"9x16": str(v)}))).lastrowid
    pid = conn.execute("insert into post(content_id, account_id, status, scheduled_at, adapter) values (?, ?, 'scheduled', "
                       "'2020-01-01T00:00:00+00:00', 'tiktok')", (cid, a)).lastrowid
    svc = PublishService(conn, EventBus(conn), ConfigStore(conn), {"tiktok": adapter(TikTok(refresh_error=True), tmp_path)})
    from datetime import datetime, timezone
    await svc.tick(datetime.now(timezone.utc))
    assert conn.execute("select status from post where id=?", (pid,)).fetchone()["status"] == "needs_human"
    assert conn.execute("select health from account where id=?", (a,)).fetchone()["health"] == "login_expired"


async def test_access_token_invalid_is_a_login_problem(connected, tmp_path):
    with pytest.raises(LoginExpired):
        await adapter(TikTok(init_error=(401, "access_token_invalid")), tmp_path).publish(post(), {"9x16": clip(tmp_path, 3 * MB)})


async def test_limits_retry_later(connected, tmp_path):
    for code, err in ((403, "spam_risk_too_many_posts"), (429, "rate_limit_exceeded"), (403, "spam_risk_too_many_pending_share")):
        with pytest.raises(RetryLater):
            await adapter(TikTok(init_error=(code, err)), tmp_path).publish(post(), {"9x16": clip(tmp_path, 3 * MB)})


async def test_tiktok_unaudited_is_needs_human(connected, tmp_path):
    with pytest.raises(NeedsHuman, match="until TikTok audits it"):
        await adapter(TikTok(init_error=(403, "unaudited_client_can_only_post_to_private_accounts")), tmp_path).publish(
            post(), {"9x16": clip(tmp_path, 3 * MB)})


async def test_tiktok_privacy_mismatch_is_needs_human(connected, tmp_path):
    with pytest.raises(NeedsHuman, match="privacy"):
        await adapter(TikTok(init_error=(400, "privacy_level_option_mismatch")), tmp_path).publish(
            post(), {"9x16": clip(tmp_path, 3 * MB)})


def test_authorize_url_for_desktop():
    url, verifier = tiktok.authorize_url("ck", "http://127.0.0.1:5000/callback/", state="s")
    q = httpx.URL(url).params
    assert url.startswith("https://www.tiktok.com/v2/auth/authorize/")
    assert q["client_key"] == "ck" and q["scope"] == "user.info.basic,video.upload,video.publish,user.info.stats,video.list"
    assert q["code_challenge"] == hashlib.sha256(verifier.encode()).hexdigest()  # TikTok's desktop flow uses hex
    assert q["code_challenge_method"] == "S256" and q["redirect_uri"] == "http://127.0.0.1:5000/callback/"


async def test_the_channel_setting_picks_the_way(connected, tmp_path):
    t = TikTok()
    await adapter(t, tmp_path).publish(post(options={"tiktok_mode": "direct"}), {"9x16": clip(tmp_path, 3 * MB)})
    assert t.init[0] == "/v2/post/publish/video/init/"


async def test_upload_error_after_init_asks_a_person(connected, tmp_path):
    class Broken(TikTok):
        def __call__(self, req):
            if str(req.url) == UPLOAD:
                raise httpx.ReadError("the answer was lost")
            return super().__call__(req)
    with pytest.raises(NeedsHuman, match="may already be online"):
        await adapter(Broken(), tmp_path, mode="direct").publish(post(), {"9x16": clip(tmp_path, 3 * MB)})


async def test_long_caption_keeps_its_credits(connected, tmp_path):
    t = TikTok()
    p = post(caption="x" * 3000 + "\nMusic: M", credits=["Music: M"])
    await adapter(t, tmp_path, mode="direct").publish(p, {"9x16": clip(tmp_path, 3 * MB)})
    title = t.init[1]["post_info"]["title"]
    assert len(title) <= 2200 and "Music: M" in title and title.endswith("#ice")


async def test_two_refreshes_at_once_use_the_refresh_token_once(connected, tmp_path):
    import asyncio
    secrets.set_account_token(9, json.dumps({"refresh_token": "r1", "access_token": "old", "expires_at": 0}))
    used = []

    async def handler(req):
        form = dict(x.split("=", 1) for x in req.content.decode().split("&"))
        used.append(form["refresh_token"])
        await asyncio.sleep(0.02)
        if form["refresh_token"] != f"r{len(used)}":  # TikTok rotates: each refresh token works once
            return httpx.Response(400, json={"error": "invalid_grant"})
        n = len(used) + 1
        return httpx.Response(200, json={"access_token": f"a{n}", "expires_in": 7200, "refresh_token": f"r{n}",
                                         "refresh_expires_in": 15552000, "open_id": "o"})
    a = tiktok.TikTokAdapter(transport=httpx.MockTransport(handler), folder_root=tmp_path)
    one, two = await asyncio.gather(a.check(9), a.check(9))
    assert one.ok and two.ok and used == ["r1"]


def test_one_chunk_is_the_whole_file():
    # A real 19.5 MB video: one chunk of 10 MB would leave chunk_size != video_size, which TikTok refuses.
    assert tiktok.chunks(19_536_280) == (19_536_280, 1)
    assert tiktok.chunks(10 * MB) == (10 * MB, 1)
    assert tiktok.chunks(23 * MB) == (10 * MB, 2)
    for size in (3 * MB, 5 * MB, 12 * MB, 19 * MB + 7, 64 * MB, 200 * MB + 3):
        chunk, count = tiktok.chunks(size)
        last = size - chunk * (count - 1)
        assert count >= 1 and (count > 1 or chunk == size) and last <= 128 * MB


async def test_tiktok_video_query_batches_of_20(connected):
    asked = []

    def api(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/v2/video/query/" and "view_count" in req.url.params["fields"]
        ids = json.loads(req.content)["filters"]["video_ids"]
        asked.append(len(ids))
        return httpx.Response(200, json={"data": {"videos": [{"id": i, "view_count": 10, "like_count": 2, "comment_count": 1,
                                                              "share_count": 3} for i in ids]}, "error": {"code": "ok"}})

    ids = [str(7000000000000000000 + i) for i in range(45)]
    got = await tiktok.TikTokAdapter(transport=httpx.MockTransport(api)).post_metrics(9, ids)
    assert asked == [20, 20, 5] and len(got) == 45
    assert (got[ids[0]].views, got[ids[0]].likes, got[ids[0]].comments, got[ids[0]].shares) == (10, 2, 1, 3)


async def test_tiktok_publish_ids_are_looked_up_first(connected):
    def api(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/v2/post/publish/status/fetch/":
            pid = json.loads(req.content)["publish_id"]
            data = {"status": "PUBLISH_COMPLETE", "publicaly_available_post_id": [7123]} if pid == "v_inbox_file~1" else \
                {"status": "SEND_TO_USER_INBOX"}
            return httpx.Response(200, json={"data": data, "error": {"code": "ok"}})
        ids = json.loads(req.content)["filters"]["video_ids"]
        assert ids == ["7123"]
        return httpx.Response(200, json={"data": {"videos": [{"id": "7123", "view_count": 5, "like_count": 0,
                                                              "comment_count": 0, "share_count": 0}]}, "error": {"code": "ok"}})

    got = await tiktok.TikTokAdapter(transport=httpx.MockTransport(api)).post_metrics(9, ["v_inbox_file~1", "v_inbox_file~2"])
    assert list(got) == ["v_inbox_file~1"] and got["v_inbox_file~1"].views == 5  # the one still in the inbox has no numbers yet


async def test_tiktok_follower_count(connected):
    def api(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/v2/user/info/" and "follower_count" in req.url.params["fields"]
        return httpx.Response(200, json={"data": {"user": {"follower_count": 321, "likes_count": 9}}, "error": {"code": "ok"}})

    m = await tiktok.TikTokAdapter(transport=httpx.MockTransport(api)).account_metrics(9)
    assert m.followers == 321


async def test_tiktok_missing_scope_asks_to_sign_in_again(connected):
    from sma.publish.base import NeedsScope
    api = lambda req: httpx.Response(401, json={"error": {"code": "scope_not_authorized", "message": "no"}})  # noqa: E731
    with pytest.raises(NeedsScope):
        await tiktok.TikTokAdapter(transport=httpx.MockTransport(api)).account_metrics(9)


def test_tiktok_asks_for_stats_and_video_list():
    assert set(tiktok.SCOPES.split(",")) >= {"user.info.stats", "video.list"}


async def test_a_login_without_the_reading_permissions_is_not_ok(connected):
    secrets.set_account_token(9, json.dumps({"refresh_token": "r1", "access_token": "a1", "expires_at": time.time() + 3600,
                                             "scope": "user.info.basic,video.upload,video.publish"}))
    s = await tiktok.TikTokAdapter().check(9)
    assert s.ok is False and "sign in again" in s.message.lower()


def test_the_granted_permissions_are_kept_with_the_login():
    t = tiktok._token({"access_token": "a", "refresh_token": "r", "expires_in": 60, "scope": "user.info.basic,video.list"})
    assert t["scope"] == "user.info.basic,video.list"
