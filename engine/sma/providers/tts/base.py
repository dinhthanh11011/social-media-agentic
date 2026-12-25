"""One interface for every voice engine. A provider speaks lines; the shared code here trims, times and cleans them."""
import array
import asyncio
import unicodedata
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from ...video.captions import WordTime, split_words

RATE = 48000
LEAD, TAIL = 0.12, 0.25  # silence kept before the first word and added after the last one


@dataclass
class TTSResult:
    vo: list[dict] = field(default_factory=list)  # [{i, dur, text, wav}], what scene-kit reads as vo.json
    words: dict[int, list[WordTime]] = field(default_factory=dict)


class TTSProvider(Protocol):
    name: str

    async def synthesize(self, lines: list[str | None], voice: str, rate: str, out_dir: Path) -> TTSResult: ...


async def ffmpeg(*args) -> None:
    p = await asyncio.create_subprocess_exec("ffmpeg", "-v", "error", "-nostdin", "-y", *map(str, args),
                                             stderr=asyncio.subprocess.PIPE)
    err = (await p.communicate())[1]
    if p.returncode:
        raise RuntimeError(f"ffmpeg: {err.decode(errors='replace')[-400:]}")


def read_wav(path: Path) -> array.array:
    with wave.open(str(path)) as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, RATE):
            raise ValueError(f"{path.name} is not {RATE} Hz mono 16-bit")
        return array.array("h", w.readframes(w.getnframes()))


def write_wav(path: Path, pcm: array.array) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


def sound_range(pcm: array.array, floor: float = 0.012) -> tuple[int, int]:
    """First and last sample of the speech; anything under `floor` of the loudest sample counts as silence."""
    step = RATE // 200
    peaks = [max(max(b), -min(b)) for b in (pcm[i:i + step] for i in range(0, len(pcm), step))]
    limit = max(peaks, default=0) * floor
    loud = [i for i, p in enumerate(peaks) if p > limit]
    if not loud:
        raise ValueError("the voice is silent")
    return loud[0] * step, min(len(pcm), (loud[-1] + 1) * step)


async def finish_wav(src: Path, out: Path) -> tuple[float, float]:
    """Any audio file -> trimmed 48 kHz mono wav. Returns (duration, seconds cut from the start)."""
    raw = out.with_suffix(".raw.wav")
    await ffmpeg("-i", src, "-af", f"aresample={RATE}:filter_size=64:cutoff=0.97", "-ac", 1, "-c:a", "pcm_s16le", raw)
    pcm = read_wav(raw)
    raw.unlink()
    a, b = sound_range(pcm)
    a, b = max(0, a - int(LEAD * RATE)), min(len(pcm), b + int(0.08 * RATE))
    cut = pcm[a:b]
    cut.extend(array.array("h", bytes(2 * int(TAIL * RATE))))
    write_wav(out, cut)
    return len(cut) / RATE, a / RATE


def _letters(w: str) -> int:
    return max(1, sum(c.isalnum() for c in unicodedata.normalize("NFC", w)))


def fit_words(text: str, heard: list[WordTime]) -> list[WordTime]:
    """Times for exactly the words of `split_words(text)`, whatever way the engine split or joined them."""
    words = split_words(text)
    if not heard or not words:
        raise ValueError(f"no word times for \"{text[:60]}\"")
    if [w.casefold() for w in words] == [h.word.casefold() for h in heard]:
        return heard
    # Walk both by letters: a letter position in the text is a moment in the voice.
    marks, at = [], 0
    for h in heard:
        n = _letters(h.word)
        marks.append((at, at + n, h))
        at += n
    scale = at / sum(map(_letters, words))

    def moment(pos: float, end: bool) -> float:
        for a, b, h in marks:
            if pos < b or (end and pos <= b):
                return h.start + (h.end - h.start) * max(0.0, pos - a) / (b - a)
        return marks[-1][2].end
    out, pos = [], 0
    for w in words:
        n = _letters(w)
        out.append(WordTime(w, moment(pos * scale + 1e-6, False), moment((pos + n) * scale - 1e-6, True)))
        pos += n
    return out


def shift(words: list[WordTime], cut: float, dur: float) -> list[WordTime]:
    return [WordTime(w.word, min(dur, max(0.0, w.start - cut)), min(dur, max(0.0, w.end - cut))) for w in words]
