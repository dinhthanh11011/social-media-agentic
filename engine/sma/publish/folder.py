"""The adapter that needs no account: a folder with everything a person needs to post by phone."""
import asyncio
import os
import re
import shutil
from datetime import datetime
from pathlib import Path

from .base import AccountStatus, Post, Published, tags

AI_LABEL = "AI-generated: turn on the platform's AI-generated content label when you post this."


def default_root() -> Path:
    return Path(os.environ.get("SMA_POST_FOLDER") or Path.home() / "Movies" / "SocialAgentic")


class FolderAdapter:
    key = "folder"
    formats = ["9x16", "16x9", "1x1", "4x5"]

    def __init__(self, root: Path | None = None):
        self.root = root or default_root()

    async def check(self, account_id: int | None = None) -> AccountStatus:
        return AccountStatus(ok=True, message=str(self.root))

    async def publish(self, post: Post, files: dict[str, Path]) -> Published:
        name = re.sub(r'[/:\\?*"<>|]+', " ", post.title).strip()[:80] or f"post {post.id}"
        d = self.root / f"{(post.scheduled_at or datetime.now()).astimezone():%Y-%m-%d} {name}"
        mark = d / ".post"
        if d.exists() and not (mark.exists() and mark.read_text().strip() == str(post.id)):
            d = d.with_name(f"{d.name} ({post.id})")  # another video with the same title on the same day
        d.mkdir(parents=True, exist_ok=True)
        (d / ".post").write_text(str(post.id))
        for fmt, src in files.items():
            shutil.copyfile(src, d / f"video-{fmt}.mp4")
        first = files.get(post.format) or next(iter(files.values()))
        p = await asyncio.create_subprocess_exec(
            "ffmpeg", "-v", "error", "-y", "-ss", "0.4", "-i", str(first), "-frames:v", "1", "-q:v", "2",
            str(d / "cover.jpg"), stdin=asyncio.subprocess.DEVNULL)
        await p.wait()
        lines = [post.caption.rstrip(), "", tags(post.hashtags), "", AI_LABEL]
        if post.youtube_description:
            lines += ["", "--- YouTube ---", post.title, "", post.youtube_description]
        (d / "post.txt").write_text("\n".join(lines) + "\n")
        return Published(id=str(post.id), url=f"file://{d}")
