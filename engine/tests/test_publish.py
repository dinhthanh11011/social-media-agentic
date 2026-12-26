import asyncio
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from sma.config.store import ConfigStore
from sma.events import EventBus
from sma.publish.base import Published, Post
from sma.publish.folder import FolderAdapter
from sma.publish.service import PublishService
from sma.workflow.errors import RetryLater

NY = ZoneInfo("America/New_York")
NOW = datetime(2027, 3, 1, 16, 30, tzinfo=timezone.utc)  # 11:30 in New York, inside a window


def video(path: Path, secs=2) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=108x192:r=30:d={secs}",
                    "-f", "lavfi", "-i", f"sine=frequency=300:sample_rate=48000:d={secs}", "-shortest",
                    "-c:v", "libx264", "-c:a", "aac", str(path)], check=True)
    return path


class FakeAdapter:
    key = "fake"
    formats = ["9x16"]

    def __init__(self, delay=0.0, fail=None):
        self.calls, self.delay, self.fail = [], delay, fail

    async def check(self):
        return {"ok": True}

    async def publish(self, post: Post, files: dict[str, Path]) -> Published:
        self.calls.append(post.id)
        await asyncio.sleep(self.delay)
        if self.fail:
            raise self.fail
        return Published(id=f"p{post.id}", url=f"https://example.test/{post.id}")


@pytest.fixture
def world(conn, tmp_path):
    p = conn.execute("insert into platform(key, name) values ('tiktok','TikTok')").lastrowid
    a = conn.execute("insert into account(platform_id, handle) values (?, 'why')", (p,)).lastrowid
    ch = conn.execute("insert into channel(account_id, name) values (?, 'Why?')", (a,)).lastrowid
    v = video(tmp_path / "run" / "video.mp4")
    cid = conn.execute(
        "insert into content(channel_id, title, caption, hashtags_json, credits_json, videos_json, status) "
        "values (?,?,?,?,?,?, 'scheduled')",
        (ch, "Why is ice slippery?", "Ice melts under you.", json.dumps(["science", "#ice"]),
         json.dumps(["Music: M"]), json.dumps({"9x16": str(v)}))).lastrowid
    pid = conn.execute("insert into post(content_id, account_id, status, scheduled_at, caption, adapter, format) "
                       "values (?,?, 'scheduled', ?, ?, 'fake', '9x16')",
                       (cid, a, (NOW - timedelta(minutes=1)).isoformat(), "Ice melts under you.\nMusic: M")).lastrowid
    return conn, cid, pid


def service(conn, adapter) -> PublishService:
    return PublishService(conn, EventBus(conn), ConfigStore(conn), {"fake": adapter})


def post(conn, pid):
    return conn.execute("select * from post where id=?", (pid,)).fetchone()


async def test_a_post_is_claimed_once(world):
    conn, cid, pid = world
    a = FakeAdapter(delay=0.05)
    s1, s2 = service(conn, a), service(conn, a)
    await asyncio.gather(s1.tick(NOW), s2.tick(NOW), s1.tick(NOW))
    assert a.calls == [pid]
    r = post(conn, pid)
    assert r["status"] == "published" and r["platform_post_id"] == f"p{pid}" and r["url"].endswith(str(pid))
    assert r["posted_at"] and r["attempts"] == 1
    assert conn.execute("select status from content where id=?", (cid,)).fetchone()["status"] == "published"
    await s1.tick(NOW + timedelta(hours=1))
    assert a.calls == [pid]


async def test_not_before_its_time(world):
    conn, _, pid = world
    a = FakeAdapter()
    await service(conn, a).tick(NOW - timedelta(minutes=5))
    assert a.calls == [] and post(conn, pid)["status"] == "scheduled"


async def test_crash_while_publishing_asks_a_person(world):
    conn, cid, pid = world
    conn.execute("update post set status='publishing' where id=?", (pid,))  # the engine died during the upload
    a = FakeAdapter()
    s = service(conn, a)
    s.recover()
    await s.tick(NOW)
    assert a.calls == []
    r = post(conn, pid)
    assert r["status"] == "needs_human" and "may already be online" in r["error"]


async def test_retry_later_moves_the_slot(world):
    conn, _, pid = world
    at = datetime(2027, 3, 1, 20, 0, tzinfo=timezone.utc)  # 15:00 in New York: between the windows
    a = FakeAdapter(fail=RetryLater(at, "daily upload limit"))
    await service(conn, a).tick(NOW)
    r = post(conn, pid)
    assert r["status"] == "scheduled" and "daily upload limit" in r["error"]
    when = datetime.fromisoformat(r["scheduled_at"]).astimezone(NY)
    assert when == datetime(2027, 3, 1, 19, 0, tzinfo=NY)  # the next window after the retry time


async def test_failure_is_recorded(world):
    conn, _, pid = world
    await service(conn, FakeAdapter(fail=RuntimeError("bad file"))).tick(NOW)
    r = post(conn, pid)
    assert r["status"] == "failed" and "bad file" in r["error"]


async def test_folder_has_everything_needed_to_post(world, tmp_path):
    conn, cid, pid = world
    conn.execute("update post set adapter='folder' where id=?", (pid,))
    root = tmp_path / "Movies"
    s = PublishService(conn, EventBus(conn), ConfigStore(conn), {"folder": FolderAdapter(root)})
    await s.tick(NOW)
    r = post(conn, pid)
    assert r["status"] == "published", r["error"]
    d = Path(r["url"].removeprefix("file://"))
    assert d.parent == root and d.name.startswith("2027-03-01 ") and "Why is ice slippery" in d.name
    assert (d / "video-9x16.mp4").stat().st_size > 1000
    assert (d / "cover.jpg").read_bytes()[:2] == b"\xff\xd8"
    text = (d / "post.txt").read_text()
    assert "Ice melts under you." in text and "Music: M" in text and "#science #ice" in text
    assert "AI-generated" in text  # the AI label is never dropped


def test_connected_accounts_get_their_platform_and_others_a_folder(conn):
    from sma import secrets
    from sma.publish.calendar import schedule_ready
    yt = conn.execute("insert into platform(key, name) values ('youtube','YouTube')").lastrowid
    tt = conn.execute("insert into platform(key, name) values ('tiktok','TikTok')").lastrowid
    a1 = conn.execute("insert into account(platform_id, handle) values (?, 'why-yt')", (yt,)).lastrowid
    a2 = conn.execute("insert into account(platform_id, handle) values (?, 'why-tt')", (tt,)).lastrowid
    secrets.set_account_token(a1, "{}")
    for a in (a1, a2):
        ch = conn.execute("insert into channel(account_id, name) values (?, 'c')", (a,)).lastrowid
        conn.execute("insert into content(channel_id, title, status) values (?, 't', 'ready')", (ch,))
    schedule_ready(conn, ConfigStore(conn), NOW)
    got = {r["account_id"]: r["adapter"] for r in conn.execute("select account_id, adapter from post")}
    assert got == {a1: "youtube", a2: "folder"}


async def test_service_passes_the_channel_settings_to_the_adapter(world):
    conn, _, pid = world
    store = ConfigStore(conn)
    ch = conn.execute("select channel_id from content").fetchone()["channel_id"]
    store.set("channel", ch, "publishing.youtube_privacy", "unlisted")
    seen = []

    class Spy(FakeAdapter):
        async def publish(self, post, files):
            seen.append(post.options)
            return await super().publish(post, files)

    await PublishService(conn, EventBus(conn), store, {"fake": Spy()}).tick(NOW)
    assert seen == [{"youtube_privacy": "unlisted", "tiktok_privacy": "SELF_ONLY", "tiktok_mode": "inbox"}]


async def test_a_paused_channel_does_not_stop_the_others(world):
    conn, cid, pid = world
    a = conn.execute("select account_id from post where id=?", (pid,)).fetchone()["account_id"]
    ch2 = conn.execute("insert into channel(account_id, name) values (?, 'Paused')", (a,)).lastrowid
    conn.execute("insert into content(channel_id, title, status, videos_json) values (?, 'x', 'ready', '{}')", (ch2,))
    store = ConfigStore(conn)
    store.set("channel", ch2, "cadence.videos", 0)
    f = FakeAdapter()
    await PublishService(conn, EventBus(conn), store, {"fake": f}).tick(NOW)
    assert f.calls == [pid] and post(conn, pid)["status"] == "published"


async def test_retry_later_without_any_slot_asks_a_person(world):
    conn, cid, pid = world
    ch = conn.execute("select channel_id from content where id=?", (cid,)).fetchone()["channel_id"]
    store = ConfigStore(conn)
    store.set("channel", ch, "cadence.videos", 0)
    f = FakeAdapter(fail=RetryLater(NOW + timedelta(hours=1), "limit"))
    await PublishService(conn, EventBus(conn), store, {"fake": f}).tick(NOW)
    assert post(conn, pid)["status"] == "needs_human"


async def test_the_licence_credits_reach_the_adapter(world):
    conn, cid, pid = world
    f = FakeAdapter()
    seen = []
    orig = f.publish

    async def spy(p, files):
        seen.append(p)
        return await orig(p, files)
    f.publish = spy
    await service(conn, f).tick(NOW)
    assert seen[0].credits == ["Music: M"]


async def test_the_youtube_title_reaches_the_adapter(world):
    conn, cid, pid = world
    conn.execute("update content set youtube_title='Why is ice slippery? Not what you think' where id=?", (cid,))
    seen = []
    f = FakeAdapter()
    orig = f.publish

    async def spy(p, files):
        seen.append(p)
        return await orig(p, files)
    f.publish = spy
    await service(conn, f).tick(NOW)
    assert seen[0].youtube_title == "Why is ice slippery? Not what you think" and seen[0].title == "Why is ice slippery?"


async def test_an_empty_video_file_asks_a_person(world):
    conn, cid, pid = world
    v = json.loads(conn.execute("select videos_json from content where id=?", (cid,)).fetchone()[0])["9x16"]
    Path(v).write_bytes(b"")
    a = FakeAdapter()
    await service(conn, a).tick(NOW)
    r = post(conn, pid)
    assert a.calls == [] and r["status"] == "needs_human" and "empty" in r["error"]


async def test_the_folder_post_survives_a_video_ffmpeg_cannot_read(world, tmp_path):
    conn, cid, pid = world
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    conn.execute("update content set videos_json=? where id=?", (json.dumps({"9x16": str(bad)}), cid))
    conn.execute("update post set adapter='folder' where id=?", (pid,))
    s = PublishService(conn, EventBus(conn), ConfigStore(conn), {"folder": FolderAdapter(tmp_path / "Movies")})
    await s.tick(NOW)
    r = post(conn, pid)
    d = Path(r["url"].removeprefix("file://"))
    assert r["status"] == "published" and (d / "post.txt").exists() and not (d / "cover.jpg").exists()
