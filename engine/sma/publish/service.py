"""Publishes posts whose time has come. A post is claimed in one SQL update, so it goes out at most once."""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from ..workflow.errors import RetryLater
from .base import LoginExpired, NeedsHuman, Post
from .calendar import next_slot, schedule_ready

log = logging.getLogger("sma.publish")


class PublishService:
    def __init__(self, conn, bus, store, adapters: dict):
        self.conn, self.bus, self.store, self.adapters = conn, bus, store, adapters

    def recover(self) -> None:
        """At engine start: a post left in `publishing` was cut off mid-upload and may already be online."""
        for r in self.conn.execute("select id from post where status='publishing'").fetchall():
            self._set(r["id"], status="needs_human",
                      error="the engine stopped during the upload: it may already be online; check, then mark it")

    async def tick(self, now: datetime) -> None:
        schedule_ready(self.conn, self.store, now)
        due = self.conn.execute("select id from post where status='scheduled' and scheduled_at<=? order by scheduled_at",
                                (now.astimezone(timezone.utc).isoformat(),)).fetchall()
        for r in due:
            try:
                await self._one(r["id"], now)
            except Exception as e:  # noqa: BLE001 - one broken post must not hold back the others
                log.exception("post %s", r["id"])
                self.conn.execute("update post set status='needs_human', error=? where id=? and status='publishing'",
                                  (f"{type(e).__name__}: {e}"[:1000], r["id"]))

    def _options(self, channel_id: int) -> dict:
        pub = self.store.resolve(channel_id=channel_id).values.publishing
        return {"youtube_privacy": pub.youtube_privacy, "tiktok_privacy": pub.tiktok_privacy,
                "tiktok_mode": pub.tiktok_mode}

    def _set(self, pid: int, **cols) -> None:
        self.conn.execute(f"update post set {', '.join(f'{k}=?' for k in cols)} where id=?", (*cols.values(), pid))
        row = self.conn.execute("select id, content_id, status, scheduled_at, url, error from post where id=?",
                                (pid,)).fetchone()
        self.bus.publish("post.updated", dict(row))

    async def _one(self, pid: int, now: datetime) -> None:
        claimed = self.conn.execute("update post set status='publishing', attempts=attempts+1 "
                                    "where id=? and status='scheduled'", (pid,)).rowcount
        if not claimed:
            return  # someone else has it
        p = self.conn.execute("select p.*, c.title, c.hashtags_json, c.videos_json, c.youtube_description, c.channel_id, "
                              "c.credits_json, c.youtube_title "
                              "from post p join content c on c.id=p.content_id where p.id=?", (pid,)).fetchone()
        adapter = self.adapters.get(p["adapter"])
        try:
            if adapter is None:
                raise NeedsHuman(f"no adapter '{p['adapter']}' is connected")
            found = {f: Path(v) for f, v in json.loads(p["videos_json"] or "{}").items() if Path(v).exists()}
            videos = {f: v for f, v in found.items() if v.stat().st_size > 0}
            if not videos:
                raise NeedsHuman("the video files are empty" if found else "the video files are gone")
            fmt = next((f for f in adapter.formats if f in videos), None)
            if fmt is None:
                raise NeedsHuman(f"{adapter.key} takes {', '.join(adapter.formats)}; this video has {', '.join(videos)}")
            files = videos if adapter.key == "folder" else {fmt: videos[fmt]}
            post = Post(id=pid, content_id=p["content_id"], account_id=p["account_id"], title=p["title"] or "",
                        caption=p["caption"], hashtags=json.loads(p["hashtags_json"] or "[]"),
                        youtube_description=p["youtube_description"] or "", youtube_title=p["youtube_title"] or "", format=fmt, ai_label=True,
                        scheduled_at=datetime.fromisoformat(p["scheduled_at"]) if p["scheduled_at"] else None,
                        options=self._options(p["channel_id"]), credits=json.loads(p["credits_json"] or "[]"))
            res = await adapter.publish(post, files)
        except RetryLater as e:
            cfg = self.store.resolve(channel_id=p["channel_id"]).values
            taken = [datetime.fromisoformat(r["scheduled_at"]) for r in self.conn.execute(
                "select scheduled_at from post where account_id=? and id<>? and scheduled_at is not null "
                "and status in ('scheduled','publishing','published','needs_human')", (p["account_id"], pid))]
            try:
                at = next_slot(cfg.cadence, taken, max(e.retry_at, now))
            except ValueError as no_slot:
                self._set(pid, status="needs_human", error=f"{e.reason}; and {no_slot}")
                return
            self._set(pid, status="scheduled", scheduled_at=at.astimezone(timezone.utc).isoformat(), error=e.reason)
            return
        except NeedsHuman as e:
            if isinstance(e, LoginExpired):
                self.conn.execute("update account set health='login_expired' where id=?", (p["account_id"],))
                self.bus.publish("account.updated", {"id": p["account_id"]})
            self._set(pid, status="needs_human", error=str(e))
            return
        except Exception as e:  # noqa: BLE001 - the upload failed before it was accepted
            log.exception("post %s failed", pid)
            self._set(pid, status="failed", error=f"{type(e).__name__}: {e}"[:1000])
            return
        self._set(pid, status="published", platform_post_id=res.id, url=res.url, format=fmt,
                  posted_at=datetime.now(timezone.utc).isoformat(), error=None)
        left = self.conn.execute("select count(*) n from post where content_id=? and status<>'published'",
                                 (p["content_id"],)).fetchone()["n"]
        if not left:
            self.conn.execute("update content set status='published' where id=?", (p["content_id"],))
