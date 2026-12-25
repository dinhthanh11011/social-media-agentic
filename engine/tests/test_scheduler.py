from datetime import datetime, timedelta, timezone

from sma.scheduler import Scheduler


class FakeRunner:
    def __init__(self):
        self.calls = []

    async def tick_retries(self, now):
        self.calls.append(now)


async def test_scheduler_tick_resumes_due_retry():
    r = FakeRunner()
    now = datetime.now(timezone.utc) + timedelta(hours=1)
    await Scheduler(r).tick(now)
    assert r.calls == [now]
