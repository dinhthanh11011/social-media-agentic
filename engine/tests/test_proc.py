import asyncio
import os

import pytest

from sma.proc import child


async def test_cancel_takes_the_grandchildren_too(tmp_path):
    pid = tmp_path / "pid"

    async def work():
        async with child("sh", "-c", f"sleep 60 & echo $! > {pid}; wait") as p:
            await p.wait()
    t = asyncio.create_task(work())
    async with asyncio.timeout(5):
        while not pid.exists() or not pid.read_text().strip():
            await asyncio.sleep(0.02)
    t.cancel()
    with pytest.raises(asyncio.CancelledError):
        await t
    await asyncio.sleep(0.1)
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)
