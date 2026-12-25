"""Periodic jobs. Phase 1: resume steps whose usage-limit wait is over."""
import asyncio
import logging
from datetime import datetime, timezone

log = logging.getLogger("sma.scheduler")


class Scheduler:
    def __init__(self, runner, interval: float = 15.0):
        self.runner = runner
        self.interval = interval

    async def tick(self, now: datetime) -> None:
        await self.runner.tick_retries(now)

    async def loop(self) -> None:
        while True:
            try:
                await self.tick(datetime.now(timezone.utc))
            except Exception:  # noqa: BLE001 - keep the loop alive
                log.exception("scheduler tick failed")
            await asyncio.sleep(self.interval)
