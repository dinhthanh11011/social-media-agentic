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


class FakePublisher:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    async def tick(self, now):
        self.calls.append(now)
        if self.fail:
            raise RuntimeError("platform down")


async def test_scheduler_tick_publishes_and_survives_a_publisher_error():
    r, p = FakeRunner(), FakePublisher(fail=True)
    now = datetime.now(timezone.utc)
    await Scheduler(r, p).tick(now)  # the runner still ticks when publishing fails
    assert p.calls == [now] and r.calls == [now]


def test_engine_state_has_a_publisher():
    from sma import paths
    from sma.api.app import EngineState
    s = EngineState.open(paths.home())
    assert "folder" in s.extra["publisher"].adapters
    s.conn.close()
