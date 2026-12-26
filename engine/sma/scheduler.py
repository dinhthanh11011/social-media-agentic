"""Periodic jobs: resume steps whose usage-limit wait is over; publish posts whose time has come."""
import asyncio
import logging
from datetime import datetime, timezone

log = logging.getLogger("sma.scheduler")


class Scheduler:
    def __init__(self, runner, publisher=None, interval: float = 15.0, *services):
        self.runner = runner
        self.publisher = publisher
        self.services = services  # metrics, engage: each has tick(now)
        self.interval = interval

    async def tick(self, now: datetime) -> None:
        await self.runner.tick_retries(now)
        if self.publisher is not None:
            try:
                await self.publisher.tick(now)
            except Exception:  # noqa: BLE001 - one bad post must not stop the rest of the tick
                log.exception("publishing failed")
        for svc in self.services:
            try:
                await svc.tick(now)
            except Exception:  # noqa: BLE001 - reading numbers or comments must never hold back the rest
                log.exception("%s failed", type(svc).__name__)

    async def loop(self) -> None:
        while True:
            try:
                await self.tick(datetime.now(timezone.utc))
            except Exception:  # noqa: BLE001 - keep the loop alive
                log.exception("scheduler tick failed")
            await asyncio.sleep(self.interval)
