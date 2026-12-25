"""Looks at the finished file, not at what was meant: numbers from ffmpeg, and a sheet of frames for the reviewer."""
import asyncio
import io
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from ..config.schema import AppConfig
from ..proc import child
from .render import SIZES, TARGET_LUFS, probe, run

FPS = 30


async def technical(mp4: Path, fmt: str, cfg: AppConfig) -> list[str]:
    """What is measurably wrong; empty = fine."""
    if not mp4.exists():
        return [f"{fmt}: the file is missing"]
    info, text = await asyncio.gather(probe(mp4), run(
        "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", mp4, "-vf", "blackdetect=d=0.5:pix_th=0.015:pic_th=0.995",
        "-af", "silencedetect=n=-50dB:d=1.5,ebur128=peak=true:framelog=quiet", "-f", "null", "-", cwd=mp4.parent))
    out, v = [], cfg.video
    if (info["width"], info["height"]) != SIZES[fmt]:
        out.append(f"the picture is {info['width']}x{info['height']}, not {'x'.join(map(str, SIZES[fmt]))}")
    if abs(info["fps"] - FPS) > 0.01:
        out.append(f"{info['fps']:.2f} frames a second, not {FPS}")
    if not v.min_seconds - 1 <= info["video"] <= v.max_seconds + 1:
        out.append(f"it lasts {info['video']:.1f} s, not {v.min_seconds} to {v.max_seconds}")
    if abs(info["video"] - info["audio"]) > 0.05:
        out.append(f"picture and sound differ by {abs(info['video'] - info['audio']):.2f} s")
    summary = text.rpartition("Summary:")[2]
    lufs = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", summary)
    peak = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summary)
    if not lufs or abs(float(lufs.group(1)) - TARGET_LUFS) > 1:
        out.append(f"loudness is {lufs.group(1) if lufs else 'unknown'} LUFS, not {TARGET_LUFS:.0f}")
    if not peak or float(peak.group(1)) > -1:
        out.append(f"the peak is {peak.group(1) if peak else 'unknown'} dB, above -1")
    out += [f"black picture at {m} s" for m in re.findall(r"black_start:([\d.]+)", text)]
    out += [f"silence at {float(m):.1f} s" for m in re.findall(r"silence_start: (-?[\d.]+)", text)]
    return [f"{fmt}: {x}" for x in out]


async def frame(mp4: Path, at: float, width: int) -> Image.Image:
    async with child("ffmpeg", "-v", "error", "-nostdin", "-ss", f"{at:.3f}", "-i", mp4, "-frames:v", "1", "-vf", f"scale={width}:-2",
                     "-f", "image2pipe", "-c:v", "png", "-", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE) as p:
        data, err = await p.communicate()
    if p.returncode or not data:
        raise RuntimeError(f"no frame at {at:.1f} s: {err.decode(errors='replace')[-200:]}")
    return Image.open(io.BytesIO(data)).convert("RGB")


async def review_sheet(mp4: Path, scene_seconds: list[float], out: Path, columns: int = 6, width: int = 260) -> None:
    """The first frame, then every scene when it has started and when everything is on screen."""
    marks, at = [("cover", 0.0)], 0.0
    for i, d in enumerate(scene_seconds):
        marks += [(f"scene {i} early", at + d * 0.35), (f"scene {i} late", at + max(d * 0.5, d - 0.6))]
        at += d
    gate = asyncio.Semaphore(4)

    async def shot(t: float) -> Image.Image:
        async with gate:
            return await frame(mp4, t, width)
    shots = await asyncio.gather(*(shot(t) for _, t in marks))
    h, label = shots[0].height, 24
    sheet = Image.new("RGB", (columns * (width + 6), -(-len(shots) // columns) * (h + label + 6)), "#303030")
    d, font = ImageDraw.Draw(sheet), ImageFont.load_default(17)
    for k, ((name, t), im) in enumerate(zip(marks, shots)):
        x, y = (k % columns) * (width + 6) + 3, (k // columns) * (h + label + 6)
        d.text((x + 2, y + 2), f"{name}  {t:.1f}s", fill="#ffd54a", font=font)
        sheet.paste(im, (x, y + label))
    sheet.save(out)
