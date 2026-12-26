"""Which voice speaks. The first choice comes from the config; the next one steps in when it does not answer."""
from pathlib import Path
from typing import Awaitable, Callable

from ...config.schema import AppConfig
from ...workflow.errors import RetryLater, StepFailed
from . import local
from .base import TTSResult
from .edge import EdgeTTS


class Voices:
    def __init__(self, choices: list[tuple[object, str]], log: Callable[[str], Awaitable[None]]):
        self.choices, self.log = choices, log
        self.name = self.voice = ""

    async def synthesize(self, lines: list[str | None], rate: str, out_dir: Path) -> TTSResult:
        for n, (tts, voice) in enumerate(self.choices):
            try:
                res = await tts.synthesize(lines, voice, rate, out_dir)
                self.name, self.voice = tts.name, voice
                self.choices = self.choices[n:]  # one voice for the whole video, also when it is spoken again
                return res
            except (RetryLater, StepFailed, RuntimeError, ValueError) as e:
                if n == len(self.choices) - 1:
                    raise
                await self.log(f"voice {tts.name} {voice} is not available ({str(e)[:200]}); using {self.choices[n + 1][0].name}")
        raise StepFailed("no voice is set up")


def get_tts(cfg: AppConfig, log: Callable[[str], Awaitable[None]]) -> Voices:
    lang, v = cfg.content.language, cfg.video
    edge = (EdgeTTS(), v.voice[lang])
    if not local.installed(lang):
        return Voices([edge], log)
    here = (local.LocalTTS(lang), v.local_voice[lang])
    # `auto`: the local Vietnamese voice is the richer one; for English both are good, and edge is lighter on the Mac.
    first_local = v.tts_provider == "local" or (v.tts_provider == "auto" and lang == "vi")
    return Voices([here, edge] if first_local else [edge, here], log)
