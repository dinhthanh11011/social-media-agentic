"""Builds scene-kit and renders a project with it, at the right loudness."""
import asyncio
import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable

from .. import paths
from ..workflow.errors import StepFailed
from .project import VideoProject

TARGET_LUFS = -16.0
SIZES = {"9x16": (1080, 1920), "16x9": (1920, 1080), "1x1": (1080, 1080), "4x5": (1080, 1350)}
DEFAULT_BRAND = {"name": "WHY?", "logo": {"text": "?"}}
Log = Callable[[str], Awaitable[None]]
_build_locks: dict[Path, asyncio.Lock] = {}


@dataclass
class RenderResult:
    video: Path
    fmt: str
    lufs: float
    duration: float


def cache_dir() -> Path:
    p = Path(os.environ.get("SMA_KIT_CACHE") or Path.home() / ".cache" / "socialagentic")
    p.mkdir(parents=True, exist_ok=True)
    return p


def kit_dir() -> Path:
    return paths.skills_dir() / "scene-kit"


async def run(*argv, cwd: Path, env: dict | None = None, on_line: Callable[[str], None] | None = None) -> str:
    """Runs a program to its end; a cancelled step takes it down too."""
    p = await asyncio.create_subprocess_exec(*map(str, argv), cwd=cwd, env={**os.environ, **(env or {})},
                                             stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                                             stderr=asyncio.subprocess.STDOUT)
    text, buf = "", ""
    try:
        while chunk := await p.stdout.read(4096):
            buf += chunk.decode(errors="replace")
            *lines, buf = re.split(r"[\r\n]", buf)
            for line in lines:
                text += line + "\n"
                if on_line:
                    on_line(line)
        text += buf
        await p.wait()
    finally:
        if p.returncode is None:
            p.kill()
            await p.wait()
    if p.returncode:
        raise StepFailed(f"{Path(str(argv[0])).name} {argv[1] if len(argv) > 1 else ''} failed ({p.returncode}): {text.strip()[-900:]}")
    return text


def newest_source(kit: Path) -> float:
    files = [kit / "Cargo.toml", kit / "Cargo.lock", *(kit / "src").rglob("*"), *(kit / "media").rglob("*")]
    return max((f.stat().st_mtime for f in files if f.is_file()), default=0)


async def kit_binary(slot: int = 0, kit: Path | None = None, log: Log | None = None) -> Path:
    """The kit binary of a render slot, rebuilt when its source is newer. Slots never share a build folder."""
    kit = kit or kit_dir()
    target = cache_dir() / f"kit-target-{slot}"
    exe = target / "release" / "scene-kit"
    async with _build_locks.setdefault(target, asyncio.Lock()):
        stamp = target / "built-from"
        same = stamp.exists() and stamp.read_text() == str(kit)
        if exe.exists() and exe.stat().st_mtime >= newest_source(kit) and (same or (not stamp.exists() and kit == kit_dir())):
            return exe
        cargo = shutil.which("cargo") or str(Path.home() / ".cargo" / "bin" / "cargo")
        if not Path(cargo).exists():
            raise StepFailed("cargo is not installed; run scripts/bootstrap.sh")
        first = cache_dir() / "kit-target-0"
        if slot and not target.exists() and first.exists():
            await run("cp", "-c", "-R", first, target, cwd=kit)  # an APFS clone: instant and takes no room
        if log:
            await log("building the scene kit" + ("" if exe.exists() else " for the first time, this takes a few minutes"))
        await run(cargo, "build", "--release", "--quiet", cwd=kit,
                  env={"CARGO_TARGET_DIR": str(target), "CARGO_HTTP_MULTIPLEXING": "false"})
        os.utime(exe)
        stamp.write_text(str(kit))
        return exe


def inputs(p: VideoProject, fmt: str, music_db: float = -20) -> list[str]:
    a = ["--scenes", p.scenes, "--brand", p.brand, "--images", p.images_dir, "--vo", p.vo, "--caps", p.caps, "--sfx", p.sfx_dir,
         "--format", fmt]
    if p.music.exists():
        a += ["--music", p.music, f"--music-db={music_db}"]
    return list(map(str, a))


def write_brand(p: VideoProject, name: str, brand: dict, lang: str) -> None:
    b = {**DEFAULT_BRAND, **({"name": name.upper()[:18], "logo": {"text": name.strip()[:1].upper() or "?"}} if name else {}), **brand}
    p.write_json(p.brand, {**b, "lang": lang})


def media_info(path: Path, text: str) -> dict:
    d = json.loads(text)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    if not v or not a:
        raise StepFailed(f"{path.name} has no {'picture' if not v else 'sound'}")
    n, m = v["avg_frame_rate"].split("/")
    return {"width": v["width"], "height": v["height"], "fps": int(n) / int(m or 1),
            "video": float(v.get("duration") or d["format"]["duration"]), "audio": float(a.get("duration") or d["format"]["duration"])}


async def probe(path: Path) -> dict:
    return media_info(path, await run("ffprobe", "-v", "error", "-of", "json", "-show_streams", "-show_format", path, cwd=path.parent))


INTEGRATED = re.compile(r"integrated (-?[\d.]+) LUFS")
FRAMES = re.compile(r"frames (\d+)/(\d+)")


async def render(p: VideoProject, fmt: str, exe: Path, music_db: float = -5, on_progress: Callable[[float], None] | None = None) -> RenderResult:
    """Two passes: measure the mix, then render it at TARGET_LUFS. The kit's limiter keeps the peaks under -1 dB."""
    out, args = p.video(fmt), inputs(p, fmt, music_db)
    out.parent.mkdir(parents=True, exist_ok=True)

    async def measured(master: float) -> float:
        m = INTEGRATED.search(await run(exe, "audio", "analyze", *args, f"--master-db={master:.2f}", cwd=p.root))
        if not m:
            raise StepFailed("the kit reported no loudness: is there a voice?")
        return float(m.group(1))
    master = TARGET_LUFS - await measured(0)
    lufs = await measured(master)
    if abs(lufs - TARGET_LUFS) > 0.4:  # the limiter took some of it away
        master += TARGET_LUFS - lufs
        lufs = await measured(master)

    def line(text: str) -> None:
        if on_progress and (m := FRAMES.search(text)):
            on_progress(100 * int(m.group(1)) / int(m.group(2)))
    part = out.with_name(f".{out.name}")  # a cancelled render never looks like a finished one
    part = part.with_suffix(".part.mp4")
    try:
        await run(exe, "render", "-o", part, *args, f"--master-db={master:.2f}", cwd=p.root, on_line=line)
        part.replace(out)
    finally:
        part.unlink(missing_ok=True)
    return RenderResult(out, fmt, lufs, (await probe(out))["video"])
