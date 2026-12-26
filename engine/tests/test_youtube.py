import json
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest

from sma import secrets
from sma.publish import youtube
from sma.publish.base import NeedsHuman, Post
from sma.workflow.errors import RetryLater

SESSION = "https://www.googleapis.com/upload/youtube/v3/videos?upload_id=abc"


@pytest.fixture
def connected():
    secrets.set_secret("youtube_client", json.dumps({"client_id": "cid", "client_secret": "sec"}))
    secrets.set_account_token(7, json.dumps({"refresh_token": "r1", "access_token": "a1", "expires_at": time.time() + 3600}))


@pytest.fixture
def clip(tmp_path) -> Path:
    p = tmp_path / "video.mp4"
    p.write_bytes(bytes(range(256)) * 4096)  # 1 MiB
    return p


def post(**k) -> Post:
    return Post(**({"id": 1, "content_id": 1, "account_id": 7, "title": "Why is ice slippery?", "caption": "Ice melts.\nMusic: M",
                    "hashtags": ["#ice", "#science"], "youtube_description": "Long text.\n\nMusic: M", "format": "9x16"} | k))


class Google:
    """A fake of the parts of Google's API the adapter uses."""

    def __init__(self, drop_after: int | None = None, upload_error: tuple[int, str] | None = None, expire_once: bool = False):
        self.expire_once = expire_once
        self.received = bytearray()
        self.calls: list[httpx.Request] = []
        self.metadata: dict | None = None
        self.drop_after, self.upload_error, self.dropped = drop_after, upload_error, False
        self.refreshes = 0

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(req)
        if req.url.host == "oauth2.googleapis.com":
            form = dict(x.split("=", 1) for x in req.content.decode().split("&"))
            if form.get("refresh_token") == "dead":
                return httpx.Response(400, json={"error": "invalid_grant"})
            self.refreshes += 1
            return httpx.Response(200, json={"access_token": f"a{self.refreshes + 1}", "expires_in": 3599})
        if req.method == "POST" and "uploadType=resumable" in str(req.url):
            if self.upload_error:
                code, reason = self.upload_error
                return httpx.Response(code, json={"error": {"code": code, "errors": [{"reason": reason}], "message": reason}})
            self.metadata = json.loads(req.content)
            self.total = int(req.headers["X-Upload-Content-Length"])
            return httpx.Response(200, headers={"Location": SESSION})
        if req.method == "PUT" and str(req.url) == SESSION:
            rng = req.headers.get("Content-Range", "")
            if self.expire_once and len(self.received) > 0:
                self.expire_once = False  # the access token ran out in the middle of the upload
                return httpx.Response(401, json={"error": {"code": 401, "message": "Invalid Credentials"}})
            if rng.startswith("bytes */"):
                h = {"Range": f"bytes=0-{len(self.received) - 1}"} if self.received else {}
                return httpx.Response(308, headers=h)
            first = int(rng.split(" ")[1].split("-")[0])
            assert first == len(self.received), "the adapter skipped or repeated bytes"
            body = req.content
            if self.drop_after is not None and not self.dropped and len(self.received) + len(body) > self.drop_after:
                self.received += body[: self.drop_after - len(self.received)]
                self.dropped = True
                raise httpx.ReadError("connection reset")
            self.received += body
            if len(self.received) < self.total:
                return httpx.Response(308, headers={"Range": f"bytes=0-{len(self.received) - 1}"})
            return httpx.Response(201, json={"id": "vid123", "status": {"uploadStatus": "uploaded"}})
        return httpx.Response(404)


def adapter(g: Google) -> youtube.YouTubeAdapter:
    return youtube.YouTubeAdapter(transport=httpx.MockTransport(g), chunk=256 * 1024, backoff=0)


async def test_resumable_upload_continues(connected, clip):
    g = Google(drop_after=300 * 1024)
    res = await adapter(g).publish(post(), {"9x16": clip})
    assert bytes(g.received) == clip.read_bytes() and g.dropped
    assert res.id == "vid123" and res.url == "https://www.youtube.com/shorts/vid123"
    assert any(c.headers.get("Content-Range", "").startswith("bytes */") for c in g.calls)  # it asked where to go on


async def test_ai_disclosure_is_sent(connected, clip):
    g = Google()
    await adapter(g).publish(post(), {"9x16": clip})
    st, sn = g.metadata["status"], g.metadata["snippet"]
    assert st["containsSyntheticMedia"] is True and st["selfDeclaredMadeForKids"] is False
    assert st["privacyStatus"] == "private"  # the default until the user picks another
    assert sn["title"] == "Why is ice slippery?" and "Music: M" in sn["description"] and "#ice" in sn["description"]
    assert sn["tags"] == ["ice", "science"]


async def test_long_titles_are_cut_and_16x9_is_a_watch_link(connected, clip):
    g = Google()
    res = await adapter(g).publish(post(title="x" * 150, format="16x9"), {"16x9": clip})
    assert len(g.metadata["snippet"]["title"]) <= 100 and res.url == "https://www.youtube.com/watch?v=vid123"


async def test_token_refresh(connected, clip):
    secrets.set_account_token(7, json.dumps({"refresh_token": "r1", "access_token": "old", "expires_at": time.time() - 5}))
    g = Google()
    await adapter(g).publish(post(), {"9x16": clip})
    assert g.refreshes == 1
    auth = [c.headers.get("Authorization") for c in g.calls if c.url.host != "oauth2.googleapis.com"]
    assert set(auth) == {"Bearer a2"}
    saved = json.loads(secrets.get_account_token(7))
    assert saved["access_token"] == "a2" and saved["refresh_token"] == "r1" and saved["expires_at"] > time.time()


async def test_expired_login_asks_a_person(connected, clip):
    secrets.set_account_token(7, json.dumps({"refresh_token": "dead", "access_token": "old", "expires_at": 0}))
    with pytest.raises(NeedsHuman, match="sign in"):
        await adapter(Google()).publish(post(), {"9x16": clip})
    assert not (await adapter(Google()).check(7)).ok


async def test_quota_error_retries_tomorrow(connected, clip):
    for reason in ("quotaExceeded", "uploadLimitExceeded"):
        with pytest.raises(RetryLater) as e:
            await adapter(Google(upload_error=(403, reason))).publish(post(), {"9x16": clip})
        pt = e.value.retry_at.astimezone(ZoneInfo("America/Los_Angeles"))
        assert (pt.hour, pt.minute) == (0, 5) and e.value.retry_at > datetime.now(timezone.utc)


async def test_other_errors_fail_with_googles_message(connected, clip):
    with pytest.raises(RuntimeError, match="forbidden"):
        await adapter(Google(upload_error=(403, "forbidden"))).publish(post(), {"9x16": clip})


def test_authorize_url_uses_pkce_and_loopback():
    url, verifier = youtube.authorize_url("cid", "http://127.0.0.1:5555", state="s")
    q = httpx.URL(url).params
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth")
    assert q["code_challenge_method"] == "S256" and q["redirect_uri"] == "http://127.0.0.1:5555"
    assert q["scope"].split() == ["https://www.googleapis.com/auth/youtube.upload",  # post videos
                                  "https://www.googleapis.com/auth/youtube.force-ssl",  # edit the channel, reply to comments
                                  "https://www.googleapis.com/auth/yt-analytics.readonly"]  # watch time
    assert q["access_type"] == "offline"
    assert 43 <= len(verifier) <= 128 and q["state"] == "s"


async def test_sign_in_saves_the_login(clip):
    secrets.set_secret("youtube_client", json.dumps({"client_id": "cid", "client_secret": "sec"}))
    seen = {}

    def google(req: httpx.Request) -> httpx.Response:
        form = dict(x.split("=", 1) for x in req.content.decode().split("&"))
        seen.update(form)
        return httpx.Response(200, json={"access_token": "A", "refresh_token": "R", "expires_in": 3599})

    async def browser(url: str) -> None:
        q = httpx.URL(url).params
        async with httpx.AsyncClient() as h:  # the user signs in; Google sends the browser back to the loopback address
            r = await h.get(q["redirect_uri"], params={"code": "C", "state": q["state"]})
            assert "close this tab" in r.text

    await youtube.sign_in(7, browser, transport=httpx.MockTransport(google), timeout=5)
    assert json.loads(secrets.get_account_token(7))["refresh_token"] == "R"
    assert seen["code"] == "C" and seen["grant_type"] == "authorization_code" and len(seen["code_verifier"]) >= 43


async def test_sign_in_rejects_a_wrong_state():
    secrets.set_secret("youtube_client", json.dumps({"client_id": "cid"}))

    async def browser(url: str) -> None:
        async with httpx.AsyncClient() as h:
            await h.get(httpx.URL(url).params["redirect_uri"], params={"code": "C", "state": "forged"})

    with pytest.raises(TimeoutError):  # a forged answer is ignored; only the real one would end the wait
        await youtube.sign_in(7, browser, transport=httpx.MockTransport(lambda r: httpx.Response(500)), timeout=0.5)
    assert secrets.get_account_token(7) is None


def test_the_downloaded_client_file_works_as_it_is():
    secrets.set_secret("youtube_client", json.dumps({"installed": {"client_id": "cid", "client_secret": "s",
                                                                   "redirect_uris": ["http://localhost"]}}))
    assert youtube.client()["client_id"] == "cid"


class LostAnswer(Google):
    """Every byte arrives, but the answer to the last chunk is lost, and so are the first `lost` status queries."""

    def __init__(self, lost: int):
        super().__init__()
        self.lost, self.queries, self.done = lost, 0, False

    def __call__(self, req):
        if req.method == "PUT" and str(req.url) == SESSION:
            rng = req.headers.get("Content-Range", "")
            if self.expire_once and len(self.received) > 0:
                self.expire_once = False  # the access token ran out in the middle of the upload
                return httpx.Response(401, json={"error": {"code": 401, "message": "Invalid Credentials"}})
            if rng.startswith("bytes */"):
                self.queries += 1
                if self.queries <= self.lost:
                    raise httpx.ConnectError("no network")
                if self.done:
                    return httpx.Response(200, json={"id": "vid123"})
            else:
                res = super().__call__(req)
                if res.status_code == 201:
                    self.done = True
                    raise httpx.ReadError("the answer was lost")
                return res
        return super().__call__(req)


async def test_status_query_is_retried_too(connected, clip):
    g = LostAnswer(lost=2)
    res = await adapter(g).publish(post(), {"9x16": clip})
    assert res.id == "vid123" and g.queries == 3


async def test_a_lost_upload_asks_a_person_not_a_retry(connected, clip):
    with pytest.raises(NeedsHuman, match="may already be online"):
        await adapter(LostAnswer(lost=99)).publish(post(), {"9x16": clip})


async def test_long_description_keeps_its_credits(connected, clip):
    g = Google()
    await adapter(g).publish(post(youtube_description="y" * 6000 + "\n\nMusic: M", credits=["Music: M"]), {"9x16": clip})
    d = g.metadata["snippet"]["description"]
    assert len(d) <= 5000 and "Music: M" in d and d.endswith("#ice #science #Shorts")


async def test_shorts_are_tagged_and_carry_the_search_title(connected, clip):
    g = Google()
    await adapter(g).publish(post(youtube_title="Why is ice slippery? The real reason"), {"9x16": clip})
    sn = g.metadata["snippet"]
    assert sn["title"] == "Why is ice slippery? The real reason" and sn["description"].endswith("#ice #science #Shorts")
    g = Google()
    await adapter(g).publish(post(format="16x9"), {"16x9": clip})
    assert "#Shorts" not in g.metadata["snippet"]["description"] and g.metadata["snippet"]["title"] == "Why is ice slippery?"


class Channel:
    """A fake of the channel and banner endpoints."""

    def __init__(self, refuse: bool = False):
        self.refuse, self.banner, self.update = refuse, None, None

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if self.refuse:
            return httpx.Response(403, json={"error": {"code": 403, "errors": [{"reason": "insufficientPermissions"}],
                                                       "message": "Request had insufficient authentication scopes."}})
        if req.url.path.endswith("/channelBanners/insert"):
            self.banner = (req.headers["Content-Type"], req.content)
            return httpx.Response(200, json={"url": "https://yt3.example/banner"})
        if req.method == "GET" and req.url.path.endswith("/channels"):
            assert req.url.params["mine"] == "true"
            return httpx.Response(200, json={"items": [{"id": "UC1", "brandingSettings": {
                "channel": {"title": "Why?", "unsubscribedTrailer": "t1"}}}]})
        if req.method == "PUT" and req.url.path.endswith("/channels"):
            assert req.url.params["part"] == "brandingSettings"
            self.update = json.loads(req.content)
            return httpx.Response(200, json=self.update)
        return httpx.Response(404)


async def test_the_channel_gets_its_description_keywords_and_banner(connected, tmp_path):
    ch = Channel()
    banner = tmp_path / "banner.png"
    banner.write_bytes(b"\x89PNG banner")
    a = youtube.YouTubeAdapter(transport=httpx.MockTransport(ch))
    cid = await a.set_branding(7, description="Everyday science in 60 seconds.", keywords=["science", "why", "explained"],
                               language="en", banner=banner)
    assert cid == "UC1" and ch.banner == ("image/png", b"\x89PNG banner")
    b = ch.update["brandingSettings"]
    assert ch.update["id"] == "UC1" and b["image"]["bannerExternalUrl"] == "https://yt3.example/banner"
    assert b["channel"] == {"title": "Why?", "unsubscribedTrailer": "t1",  # what was there is kept: the update replaces the part
                            "description": "Everyday science in 60 seconds.", "keywords": "science why explained",
                            "defaultLanguage": "en"}


async def test_keywords_with_spaces_are_quoted():
    assert youtube.keyword_text(["science", "science explained", "why"]) == 'science "science explained" why'


async def test_a_login_without_the_channel_permission_asks_to_sign_in_again(connected):
    a = youtube.YouTubeAdapter(transport=httpx.MockTransport(Channel(refuse=True)))
    with pytest.raises(NeedsHuman, match="sign in again"):
        await a.set_branding(7, description="d")


async def test_a_token_that_runs_out_mid_upload_is_renewed_once(connected, clip):
    g = Google(expire_once=True)
    res = await adapter(g).publish(post(), {"9x16": clip})
    assert res.id == "vid123" and bytes(g.received) == clip.read_bytes() and g.refreshes == 1
    assert g.calls[-1].headers["Authorization"] == "Bearer a2"


class Stats:
    def __init__(self, analytics=True, scope_ok=True):
        self.analytics, self.scope_ok, self.video_calls = analytics, scope_ok, []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if not self.scope_ok:
            return httpx.Response(403, json={"error": {"code": 403, "errors": [{"reason": "insufficientPermissions"}],
                                                       "message": "Request had insufficient authentication scopes."}})
        if req.url.host == "youtubeanalytics.googleapis.com":
            if not self.analytics:
                return httpx.Response(403, json={"error": {"code": 403, "errors": [{"reason": "forbidden"}], "message": "no"}})
            assert req.url.params["ids"] == "channel==MINE" and req.url.params["dimensions"] == "video"
            ids = req.url.params["filters"].removeprefix("video==").split(",")
            return httpx.Response(200, json={"columnHeaders": [{"name": "video"}, {"name": "estimatedMinutesWatched"},
                                                               {"name": "averageViewDuration"}],
                                             "rows": [[i, 3, 21] for i in ids]})
        if req.url.path.endswith("/videos"):
            ids = req.url.params["id"].split(",")
            self.video_calls.append(len(ids))
            return httpx.Response(200, json={"items": [{"id": i, "statistics": {"viewCount": "120", "likeCount": "7",
                                                                                "commentCount": "2"}} for i in ids]})
        if req.url.path.endswith("/channels"):
            return httpx.Response(200, json={"items": [{"id": "UC1", "statistics": {"subscriberCount": "55", "viewCount": "900"}}]})
        return httpx.Response(404)


async def test_youtube_stats_parsed(connected):
    s = Stats(analytics=False)
    ids = [f"v{i}" for i in range(60)]
    got = await youtube.YouTubeAdapter(transport=httpx.MockTransport(s)).post_metrics(7, ids)
    assert s.video_calls == [50, 10] and len(got) == 60
    m = got["v0"]
    assert (m.views, m.likes, m.comments, m.shares, m.watch_time_s) == (120, 7, 2, None, None)
    a = await youtube.YouTubeAdapter(transport=httpx.MockTransport(s)).account_metrics(7)
    assert (a.followers, a.views) == (55, 900)


async def test_youtube_watch_time_from_analytics(connected):
    got = await youtube.YouTubeAdapter(transport=httpx.MockTransport(Stats())).post_metrics(7, ["v1"])
    assert got["v1"].watch_time_s == 180 and got["v1"].avg_view_s == 21


async def test_missing_scope_asks_to_sign_in_again(connected):
    from sma.publish.base import NeedsScope
    with pytest.raises(NeedsScope, match="sign in again"):
        await youtube.YouTubeAdapter(transport=httpx.MockTransport(Stats(scope_ok=False))).post_metrics(7, ["v1"])


async def test_metrics_leave_quota_for_uploads(connected, conn):
    from sma.config.store import ConfigStore
    from sma.publish.quota import QuotaBook
    p = conn.execute("insert into platform(key, name) values ('youtube','YouTube')").lastrowid
    conn.execute("insert into account(id, platform_id, handle) values (7, ?, 'why')", (p,))
    conn.execute("insert into account(id, platform_id, handle) values (8, ?, 'vi')", (p,))
    store = ConfigStore(conn)
    store.set("global", None, "publishing.youtube_daily_units", 10000)
    store.set("global", None, "cadence.max_per_day", 3)  # room kept for three uploads: 4800 units
    book = QuotaBook(conn, store)
    book.add(8, 5199)  # the other channel of the same Google Cloud project spent most of it
    s = Stats(analytics=False)
    a = youtube.YouTubeAdapter(transport=httpx.MockTransport(s), quota=book)
    await a.post_metrics(7, ["v1"])  # 5199 + 1 = 5200: the last unit reads may use
    with pytest.raises(RetryLater):
        await a.post_metrics(7, ["v2"])
    assert s.video_calls == [1] and book.spent(7) == 5200 == book.spent(8)  # one count for the whole project
    assert QuotaBook(conn, store).spent(7) == 5200  # the count lives in the database, not in memory


async def test_a_small_quota_still_keeps_a_fifth(connected, conn):
    from sma.config.store import ConfigStore
    from sma.publish.quota import QuotaBook
    store = ConfigStore(conn)
    store.set("global", None, "publishing.youtube_daily_units", 100000)  # a raised quota: the fifth is the bigger reserve
    book = QuotaBook(conn, store)
    book.add(7, 80000)
    assert not book.may_read(7, 1)


def thread(cid, text, author, when, video="v1"):
    return {"id": cid, "snippet": {"videoId": video, "topLevelComment": {"id": cid, "snippet": {
        "textOriginal": text, "authorDisplayName": author, "authorChannelId": {"value": f"UC{author}"}, "publishedAt": when}}}}


async def test_youtube_comment_threads_parsed(connected):
    asked = []

    def api(req: httpx.Request) -> httpx.Response:
        assert req.url.path.endswith("/commentThreads") and req.url.params["part"] == "snippet"
        asked.append(req.url.params["videoId"])
        return httpx.Response(200, json={"items": [thread("c2", "Second", "Bo", "2027-03-01T10:00:00Z"),
                                                   thread("c1", "Old one", "Al", "2027-02-01T10:00:00Z")]})

    got = await youtube.YouTubeAdapter(transport=httpx.MockTransport(api)).fetch_comments(7, ["v1"], since="2027-02-15T00:00:00Z")
    assert asked == ["v1"] and [c.platform_comment_id for c in got] == ["c2"]  # older than `since`: already seen
    c = got[0]
    assert (c.text, c.author_name, c.author_id, c.platform_post_id) == ("Second", "Bo", "UCBo", "v1")


async def test_youtube_reply_sent(connected):
    from sma.publish.base import Comment
    sent = {}

    def api(req: httpx.Request) -> httpx.Response:
        assert req.method == "POST" and req.url.path.endswith("/comments") and req.url.params["part"] == "snippet"
        sent.update(json.loads(req.content))
        return httpx.Response(200, json={"id": "r1"})

    c = Comment("c2", "v1", "UCBo", "Bo", "Why?", "2027-03-01T10:00:00Z")
    rid = await youtube.YouTubeAdapter(transport=httpx.MockTransport(api)).reply(7, c, "Because ice melts.")
    assert rid == "r1" and sent == {"snippet": {"parentId": "c2", "textOriginal": "Because ice melts."}}


async def test_the_channel_id_comes_with_its_figures(connected):
    a = await youtube.YouTubeAdapter(transport=httpx.MockTransport(Stats(analytics=False))).account_metrics(7)
    assert a.user_id == "UC1"


async def test_a_video_with_comments_off_is_skipped(connected):
    def api(req: httpx.Request) -> httpx.Response:
        if req.url.params["videoId"] == "private1":
            return httpx.Response(403, json={"error": {"code": 403, "errors": [{"reason": "commentsDisabled"}],
                                                       "message": "The video has disabled comments."}})
        return httpx.Response(200, json={"items": [thread("c9", "Hi", "Bo", "2027-03-01T10:00:00Z", video="v2")]})

    got = await youtube.YouTubeAdapter(transport=httpx.MockTransport(api)).fetch_comments(7, ["private1", "v2"], since=None)
    assert [c.platform_comment_id for c in got] == ["c9"]


async def test_a_youtube_login_without_comment_permission_is_not_ok(connected):
    secrets.set_account_token(7, json.dumps({"refresh_token": "r1", "access_token": "a1", "expires_at": time.time() + 3600,
                                             "scope": "https://www.googleapis.com/auth/youtube.upload"}))
    s = await youtube.YouTubeAdapter().check(7)
    assert s.ok is False and "sign in again" in s.message.lower()


def test_youtube_prefers_a_wide_video():
    from sma.publish.youtube import YouTubeAdapter
    assert YouTubeAdapter.formats[0] == "16x9" and "9x16" in YouTubeAdapter.formats
