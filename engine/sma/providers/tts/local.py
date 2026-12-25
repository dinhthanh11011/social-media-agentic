"""Voices that run on this Mac: Kokoro (English) and VieNeu (Vietnamese). No network, no limits, no cost."""
import asyncio
import json
import os
from pathlib import Path

from ... import paths
from ...video.captions import WordTime
from ...workflow.errors import StepFailed
from .base import TTSResult, ffmpeg, finish_wav, fit_words, shift

ENGINES = {"en": "kokoro", "vi": "vieneu"}
WORKER = Path(__file__).with_name("local_worker.py")


def python() -> Path:
    return Path(os.environ.get("SMA_VOICES") or paths.home() / "voices") / "bin" / "python"


def installed(lang: str) -> bool:
    return lang in ENGINES and (python().parent.parent / f"ready-{ENGINES[lang]}").exists()


class LocalTTS:
    name = "local"

    def __init__(self, lang: str):
        self.engine = ENGINES[lang]

    async def synthesize(self, lines: list[str | None], voice: str, rate: str, out_dir: Path) -> TTSResult:
        out_dir.mkdir(parents=True, exist_ok=True)
        speed = 1 + int(rate.strip().rstrip("%")) / 100
        own_speed = self.engine == "kokoro"  # VieNeu has no speed setting: ffmpeg does it, without changing the pitch
        todo = {i: t for i, t in enumerate(lines) if t}
        raw = {i: out_dir / f"raw-{i}.wav" for i in todo}
        said = await self._work({"engine": self.engine, "voice": voice, "speed": speed if own_speed else 1.0,
                                 "lines": [{"i": i, "text": t, "wav": str(raw[i])} for i, t in todo.items()]})
        if missing := sorted(set(todo) - set(said)):
            raise StepFailed(f"the local voice skipped scenes {missing}")
        res = TTSResult()
        for i, text in todo.items():
            wav, src, k = out_dir / f"vo-{i}.wav", raw[i], 1.0
            if not own_speed and speed != 1:
                src, k = out_dir / f"fast-{i}.wav", speed
                await ffmpeg("-i", raw[i], "-af", f"atempo={speed:.4f}", src)
            dur, cut = await finish_wav(src, wav)
            heard = [WordTime(w, a / k, b / k) for w, a, b in said[i]]
            res.words[i] = shift(fit_words(text, heard), cut, dur)
            res.vo.append({"i": i, "dur": round(dur, 3), "text": text, "wav": wav.name})
            for f in {raw[i], src}:
                f.unlink()
        return res

    async def _work(self, job: dict) -> dict[int, list]:
        p = await asyncio.create_subprocess_exec(
            str(python()), "-I", str(WORKER), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, env={**os.environ, "HF_HUB_OFFLINE": "1"})
        try:
            out, err = await p.communicate(json.dumps(job, ensure_ascii=False).encode())
        finally:
            if p.returncode is None:
                p.kill()
                await p.wait()
        if p.returncode:
            raise StepFailed(f"the local voice failed: {err.decode(errors='replace').strip()[-500:]}")
        return {d["i"]: d["words"] for d in map(json.loads, out.decode().splitlines())}
