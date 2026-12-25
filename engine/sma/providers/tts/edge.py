"""edge-tts: free, online, no key. It reports the time of every word."""
import asyncio
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiohttp
import edge_tts
from edge_tts.exceptions import EdgeTTSException

from ...video.captions import WordTime
from ...workflow.errors import RetryLater
from .base import TTSResult, finish_wav, fit_words, shift

BACKOFF = (2, 4, 8)


class EdgeTTS:
    name = "edge"

    async def synthesize(self, lines: list[str | None], voice: str, rate: str, out_dir: Path) -> TTSResult:
        out_dir.mkdir(parents=True, exist_ok=True)
        cache = out_dir.parent / "tts-cache"
        cache.mkdir(exist_ok=True)
        gate = asyncio.Semaphore(3)

        async def one(i: int, text: str) -> tuple[dict, list[WordTime]]:
            # What was already spoken is kept: a retry after a service failure only asks for the rest.
            mp3 = cache / f"{hashlib.sha256(f'{voice}|{rate}|{text}'.encode()).hexdigest()[:24]}.mp3"
            times = mp3.with_suffix(".json")
            if not times.exists():
                async with gate:
                    heard = await self._speak(text, voice, rate, mp3)
                times.write_text(json.dumps([[w.word, w.start, w.end] for w in heard], ensure_ascii=False))
            heard = [WordTime(*w) for w in json.loads(times.read_text())]
            wav = out_dir / f"vo-{i}.wav"
            dur, cut = await finish_wav(mp3, wav)
            return {"i": i, "dur": round(dur, 3), "text": text, "wav": wav.name}, shift(fit_words(text, heard), cut, dur)

        todo = [(i, t) for i, t in enumerate(lines) if t]
        done = await asyncio.gather(*(one(i, t) for i, t in todo), return_exceptions=True)
        for d in done:
            if isinstance(d, BaseException):
                raise d
        return TTSResult([vo for vo, _ in done], {vo["i"]: words for vo, words in done})

    async def _speak(self, text: str, voice: str, rate: str, mp3: Path) -> list[WordTime]:
        for wait in (*BACKOFF, None):
            try:
                audio, heard = bytearray(), []
                async for c in edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary",
                                                     connect_timeout=8, receive_timeout=20).stream():
                    if c["type"] == "audio":
                        audio += c["data"]
                    elif c["type"] == "WordBoundary":
                        a = c["offset"] / 1e7
                        heard.append(WordTime(c["text"], a, a + c["duration"] / 1e7))
                mp3.write_bytes(audio)
                return heard
            except (EdgeTTSException, aiohttp.ClientError, OSError, asyncio.TimeoutError) as e:
                if wait is None:
                    raise RetryLater(datetime.now(timezone.utc) + timedelta(minutes=10),
                                     f"the voice service does not answer: {type(e).__name__}") from e
                await asyncio.sleep(wait)
