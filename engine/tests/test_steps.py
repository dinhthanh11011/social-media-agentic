import asyncio

import pytest

from sma.config.schema import AppConfig
from sma.events import EventBus
from sma.workflow import steps
from sma.workflow.errors import Cancelled


@pytest.fixture
def ctx(conn, tmp_path):
    conn.execute("insert into workflow(name, version, yaml, is_current) values ('w', 1, 'x', 1)")
    conn.execute("insert into run(workflow_id, status) values (1, 'running')")
    conn.execute("insert into step_run(run_id, step_id, type, status) values (1, 's', 'demo.sleep', 'running')")
    bus = EventBus(conn)
    return steps.StepContext(conn=conn, bus=bus, run_id=1, step_id="s", step_run_id=1, channel_id=None,
                             params={"seconds": 0, "ticks": 2}, inputs={}, config=AppConfig(),
                             cancel_event=asyncio.Event())


def test_registry_has_demo_steps():
    assert {"demo.sleep", "demo.fail"} <= set(steps.registry())


async def test_progress_clamped_and_persisted(ctx, conn):
    await ctx.progress(150, "hi")
    r = conn.execute("select progress, message from step_run where id=1").fetchone()
    assert r["progress"] == 100 and r["message"] == "hi"
    assert conn.execute("select type from event_log").fetchone()["type"] == "step.updated"


async def test_artifact_recorded_with_event(ctx, conn):
    f = ctx.workdir / "a.txt"
    f.write_text("x")
    aid = await ctx.artifact(f, "text", "A")
    r = conn.execute("select * from artifact where id=?", (aid,)).fetchone()
    assert r["path"] == str(f) and r["kind"] == "text"
    assert "artifact.added" in [e["type"] for e in conn.execute("select type from event_log")]


async def test_log_and_cost(ctx, conn):
    await ctx.log("line one")
    await ctx.cost("claude", 0.05, 1)
    assert conn.execute("select line from step_log").fetchone()["line"] == "line one"
    assert conn.execute("select usd from cost_entry").fetchone()["usd"] == 0.05


async def test_workdir_under_runs(ctx):
    assert ctx.workdir.is_dir() and ctx.workdir.parts[-2:] == ("1", "s")


async def test_check_cancelled(ctx):
    ctx.cancel_event.set()
    with pytest.raises(Cancelled):
        ctx.check_cancelled()


async def test_demo_sleep_runs(ctx):
    out = await steps.registry()["demo.sleep"](ctx)
    assert out == {"ok": True}
    assert (ctx.workdir / "note.txt").exists()
