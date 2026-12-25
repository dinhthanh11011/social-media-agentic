from typing import Awaitable, Callable

from ...config.schema import AppConfig
from .base import TTSProvider
from .edge import EdgeTTS


async def get_tts(cfg: AppConfig, log: Callable[[str], Awaitable[None]]) -> TTSProvider:
    return EdgeTTS()
