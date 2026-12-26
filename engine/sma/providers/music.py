"""Music beds from Incompetech (Kevin MacLeod, CC BY 4.0). Downloaded once, levelled once, then reused."""
import asyncio
import zlib
from pathlib import Path
from urllib.parse import quote

import httpx

from .. import paths
from . import bed
from .tts.base import ffmpeg

# Calm, steady, no vocals, no sudden changes: they stay under a voice.
TRACKS = ["Inspired", "Wallpaper", "Carefree", "Life of Riley", "Daily Beetle"]
URL = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/{}.mp3"
BED_LUFS = -20  # every bed at one loudness, so one music level fits all


def pick(topic: str) -> str:
    return TRACKS[zlib.crc32(topic.encode()) % len(TRACKS)]


def credit(title: str) -> str:
    return f"Music: \"{title}\" by Kevin MacLeod (incompetech.com), CC BY 4.0"


async def _level(src: Path, out: Path) -> None:
    await ffmpeg("-i", src, "-map", "0:a:0", "-af", f"loudnorm=I={BED_LUFS}:TP=-3:LRA=7,aresample=48000", "-b:a", "192k", out)


async def compose(topic: str, seconds: float, out: Path) -> None:
    raw = out.with_suffix(".raw.wav")
    try:
        await asyncio.to_thread(bed.write, raw, seconds, zlib.crc32(topic.encode()))
        await _level(raw, out)
    finally:
        raw.unlink(missing_ok=True)


async def fetch(title: str, transport: httpx.AsyncBaseTransport | None = None, seconds: float = 90) -> Path:
    """The levelled track; raises when it does not arrive within `seconds`."""
    folder = paths.assets_dir() / "music"
    folder.mkdir(exist_ok=True)
    out = folder / f"{title.lower().replace(' ', '-')}.mp3"
    if out.exists():
        return out
    raw, part = out.with_suffix(".download"), out.with_suffix(".part.mp3")
    try:
        async with asyncio.timeout(seconds), httpx.AsyncClient(
                timeout=httpx.Timeout(30, connect=10), follow_redirects=True, transport=transport) as http:
            r = await http.get(URL.format(quote(title)))
            r.raise_for_status()
            raw.write_bytes(r.content)
        await _level(raw, part)
        part.replace(out)
    finally:
        raw.unlink(missing_ok=True)
        part.unlink(missing_ok=True)
    return out
