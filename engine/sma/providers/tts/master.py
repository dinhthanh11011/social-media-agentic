"""Gives every voice the same broadcast sound: no rumble, even level, clear consonants. Lengths never change."""
import asyncio
import re
from pathlib import Path

from .base import ffmpeg

VOICE_LUFS = -18.0
CHAIN = ("highpass=f=75,acompressor=threshold=-22dB:ratio=2.5:attack=8:release=140:makeup=1.5,"
         "equalizer=f=240:t=q:w=1:g=-1.5,equalizer=f=3400:t=q:w=1.1:g=1.8,deesser=i=0.25")


async def loudness(*inputs: Path) -> tuple[float, float]:
    """(integrated LUFS, true peak dB) of the files played one after another."""
    args = [a for f in inputs for a in ("-i", str(f))]
    graph = "".join(f"[{i}:a:0]" for i in range(len(inputs))) + f"concat=n={len(inputs)}:v=0:a=1,ebur128=peak=true[o]"
    p = await asyncio.create_subprocess_exec("ffmpeg", "-nostdin", "-hide_banner", *args, "-filter_complex", graph,
                                             "-map", "[o]", "-f", "null", "-", stderr=asyncio.subprocess.PIPE)
    text = (await p.communicate())[1].decode(errors="replace").rpartition("Summary:")[2]
    i, peak = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", text), re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", text)
    if not i or not peak:
        raise RuntimeError("could not measure the loudness")
    return float(i.group(1)), float(peak.group(1))


async def master(wavs: list[Path]) -> None:
    """One gain for all scenes, so the voice does not jump between them."""
    async def each(chain: str) -> None:
        async def one(f: Path) -> None:
            tmp = f.with_suffix(".tmp.wav")
            await ffmpeg("-i", f, "-af", chain, "-c:a", "pcm_s16le", "-ar", 48000, tmp)
            tmp.replace(f)
        await asyncio.gather(*(one(f) for f in wavs))
    await each(CHAIN)
    gain = VOICE_LUFS - (await loudness(*wavs))[0]
    await each(f"volume={gain:.2f}dB,alimiter=limit=0.79:level=0:latency=1")
