import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from sma.config.store import ConfigStore
from sma.events import EventBus
from sma.workflow import steps
from sma.workflow.defs import WorkflowRepo
from sma.workflow.errors import RetryLater
from sma.workflow.runner import Runner

FAST = 0.0
TIMES: dict[str, list] = {}


@steps.step_type("test.limit")
async def _limit(ctx):
    flag = ctx.workdir / "limited"
    if not flag.exists():
        flag.write_text("1")
        raise RetryLater(datetime.now(timezone.utc) + timedelta(minutes=5), "usage limit")
    return {"ok": True}


@steps.step_type("test.stamp")
async def _stamp(ctx):
    start = asyncio.get_running_loop().time()
    await asyncio.sleep(0.05)
    TIMES.setdefault(ctx.params["key"], []).append((start, asyncio.get_running_loop().time(), ctx.slot_index))
    return {"slot": ctx.slot_index}


def types():
    return set(steps.registry())


def wf(name, body):
    return f"name: {name}\nsteps:\n{body}"


@pytest.fixture
def env(conn):
    bus = EventBus(conn)
    store = ConfigStore(conn)
    repo = WorkflowRepo(conn)
    runner = Runner(conn, bus, store, repo, backoff_base=0)
    return conn, bus, store, repo, runner


async def wait_status(conn, run_id, statuses, timeout=5.0):
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        s = conn.execute("select status from run where id=?", (run_id,)).fetchone()["status"]
        if s in statuses:
            return s
        if asyncio.get_running_loop().time() > deadline:
            raise AssertionError(f"run {run_id} stuck in {s}")
        await asyncio.sleep(0.01)


def step_rows(conn, run_id):
    return {r["step_id"]: r for r in conn.execute("select * from step_run where run_id=?", (run_id,))}


LINEAR = wf("lin", """  - {id: a, type: demo.sleep, params: {seconds: 0, ticks: 1}}
  - {id: b, type: demo.sleep, needs: [a], params: {seconds: 0, ticks: 1}}
  - {id: c, type: demo.sleep, needs: [b], params: {seconds: 0, ticks: 1}}
""")


async def test_run_succeeds_in_topo_order(env):
    conn, _, _, repo, runner = env
    repo.save(LINEAR, types())
    rid = await runner.start("lin", None)
    assert await wait_status(conn, rid, {"succeeded", "failed"}) == "succeeded"
    s = step_rows(conn, rid)
    assert s["a"]["finished_at"] <= s["b"]["started_at"] <= s["c"]["started_at"]
    assert conn.execute("select progress from run where id=?", (rid,)).fetchone()["progress"] == 100


async def test_parallel_branches_both_run(env):
    conn, _, _, repo, runner = env
    repo.save(wf("par", """  - {id: a, type: demo.sleep, params: {seconds: 0, ticks: 1}}
  - {id: b, type: demo.sleep, needs: [a], params: {seconds: 0.1, ticks: 1}}
  - {id: c, type: demo.sleep, needs: [a], params: {seconds: 0.1, ticks: 1}}
  - {id: d, type: demo.sleep, needs: [b, c], params: {seconds: 0, ticks: 1}}
"""), types())
    rid = await runner.start("par", None)
    assert await wait_status(conn, rid, {"succeeded", "failed"}) == "succeeded"
    s = step_rows(conn, rid)
    assert s["b"]["started_at"] < s["c"]["finished_at"] and s["c"]["started_at"] < s["b"]["finished_at"]


GATED = wf("gated", """  - {id: a, type: demo.sleep, gate: true, params: {seconds: 0, ticks: 1}}
  - {id: b, type: demo.sleep, needs: [a], params: {seconds: 0, ticks: 1}}
""")


async def test_gate_waits_then_approve_continues(env):
    conn, _, _, repo, runner = env
    repo.save(GATED, types())
    rid = await runner.start("gated", None)
    assert await wait_status(conn, rid, {"waiting_approval"}) == "waiting_approval"
    assert step_rows(conn, rid)["b"]["status"] == "pending"
    await runner.approve(rid, "a")
    assert await wait_status(conn, rid, {"succeeded"}) == "succeeded"


async def test_reject_cancels_run(env):
    conn, _, _, repo, runner = env
    repo.save(GATED, types())
    rid = await runner.start("gated", None)
    await wait_status(conn, rid, {"waiting_approval"})
    await runner.reject(rid, "a", "bad script")
    assert await wait_status(conn, rid, {"cancelled"}) == "cancelled"
    assert step_rows(conn, rid)["b"]["status"] == "cancelled"


async def test_retry_then_fail(env):
    conn, _, _, repo, runner = env
    repo.save(wf("f", "  - {id: a, type: demo.fail, retries: 1, params: {times: 3}}\n"), types())
    rid = await runner.start("f", None)
    assert await wait_status(conn, rid, {"failed", "succeeded"}) == "failed"
    a = step_rows(conn, rid)["a"]
    assert a["status"] == "failed" and a["attempts"] == 2 and "planned failure" in a["error"]


async def test_retry_then_succeed(env):
    conn, _, _, repo, runner = env
    repo.save(wf("f", "  - {id: a, type: demo.fail, retries: 1, params: {times: 1}}\n"), types())
    rid = await runner.start("f", None)
    assert await wait_status(conn, rid, {"failed", "succeeded"}) == "succeeded"


async def test_disabled_step_skipped(env):
    conn, _, _, repo, runner = env
    repo.save(LINEAR.replace("{id: b, type", "{id: b, enabled: false, type"), types())
    rid = await runner.start("lin", None)
    assert await wait_status(conn, rid, {"succeeded", "failed"}) == "succeeded"
    assert step_rows(conn, rid)["b"]["status"] == "skipped"


async def test_rerun_from_keeps_upstream(env):
    conn, _, _, repo, runner = env
    repo.save(LINEAR, types())
    rid = await runner.start("lin", None)
    await wait_status(conn, rid, {"succeeded"})
    before = step_rows(conn, rid)
    await asyncio.sleep(0.01)
    await runner.rerun_from(rid, "b")
    assert await wait_status(conn, rid, {"succeeded"}) == "succeeded"
    after = step_rows(conn, rid)
    assert after["a"]["finished_at"] == before["a"]["finished_at"]
    assert after["c"]["finished_at"] > before["c"]["finished_at"]


async def test_resume_after_crash(env):
    conn, bus, store, repo, runner = env
    repo.save(LINEAR, types())
    rid = await runner.start("lin", None)
    await wait_status(conn, rid, {"succeeded"})
    conn.execute("update step_run set status='running', progress=40 where run_id=? and step_id='c'", (rid,))
    conn.execute("update run set status='running' where id=?", (rid,))
    fresh = Runner(conn, bus, store, repo, backoff_base=0)
    await fresh.resume_incomplete()
    assert await wait_status(conn, rid, {"succeeded"}) == "succeeded"
    assert step_rows(conn, rid)["c"]["progress"] == 100


async def test_run_pins_workflow_version(env):
    conn, _, _, repo, runner = env
    repo.save(GATED, types())
    rid = await runner.start("gated", None)
    await wait_status(conn, rid, {"waiting_approval"})
    repo.save(GATED + "  - {id: z, type: demo.sleep, params: {seconds: 0, ticks: 1}}\n", types())
    await runner.approve(rid, "a")
    await wait_status(conn, rid, {"succeeded"})
    assert set(step_rows(conn, rid)) == {"a", "b"}


async def test_usage_limit_waits(env):
    conn, _, _, repo, runner = env
    repo.save(wf("lim", "  - {id: a, type: test.limit}\n"), types())
    rid = await runner.start("lim", None)
    assert await wait_status(conn, rid, {"waiting_limit"}) == "waiting_limit"
    assert step_rows(conn, rid)["a"]["retry_at"]
    await runner.tick_retries(datetime.now(timezone.utc))
    assert conn.execute("select status from run where id=?", (rid,)).fetchone()["status"] == "waiting_limit"
    await runner.tick_retries(datetime.now(timezone.utc) + timedelta(minutes=6))
    assert await wait_status(conn, rid, {"succeeded"}) == "succeeded"


async def test_budget_blocks_start(env):
    conn, _, store, repo, runner = env
    repo.save(LINEAR, types())
    store.set("global", None, "budget.monthly_cap_usd", 1.0)
    conn.execute("insert into cost_entry(provider, usd) values ('claude', 1.5)")
    rid = await runner.start("lin", None)
    assert conn.execute("select status from run where id=?", (rid,)).fetchone()["status"] == "blocked_budget"


async def test_slot_limits_concurrency(env):
    conn, _, _, repo, runner = env
    TIMES.clear()
    repo.save(wf("sl", "  - {id: a, type: test.stamp, slot: renders, params: {key: r}}\n"), types())
    r1 = await runner.start("sl", None)
    r2 = await runner.start("sl", None)
    await wait_status(conn, r1, {"succeeded"})
    await wait_status(conn, r2, {"succeeded"})
    (s1, e1, i1), (s2, e2, i2) = sorted(TIMES["r"])
    assert e1 <= s2 and i1 == i2 == 0


async def test_cancel_running(env):
    conn, _, _, repo, runner = env
    repo.save(wf("long", "  - {id: a, type: demo.sleep, params: {seconds: 5, ticks: 50}}\n"), types())
    rid = await runner.start("long", None)
    await wait_status(conn, rid, {"running"})
    await runner.cancel(rid)
    assert await wait_status(conn, rid, {"cancelled"}) == "cancelled"
    assert step_rows(conn, rid)["a"]["status"] == "cancelled"


async def test_events_emitted_for_transitions(env):
    conn, _, _, repo, runner = env
    repo.save(LINEAR, types())
    rid = await runner.start("lin", None)
    await wait_status(conn, rid, {"succeeded"})
    types_seen = [r["type"] for r in conn.execute("select type from event_log")]
    assert "run.updated" in types_seen and "step.updated" in types_seen


async def test_gated_step_finished_at_set_before_approval(env):
    conn, _, _, repo, runner = env
    repo.save(GATED, types())
    rid = await runner.start("gated", None)
    await wait_status(conn, rid, {"waiting_approval"})
    a = step_rows(conn, rid)["a"]
    assert a["finished_at"] is not None
    await runner.approve(rid, "a")
    await wait_status(conn, rid, {"succeeded"})
    assert step_rows(conn, rid)["a"]["finished_at"] == a["finished_at"]


async def test_approve_only_when_waiting_approval(env):
    from sma.workflow.runner import InvalidTransition
    conn, _, _, repo, runner = env
    repo.save(wf("slowgate", "  - {id: a, type: demo.sleep, gate: true, params: {seconds: 0.3, ticks: 3}}\n"), types())
    rid = await runner.start("slowgate", None)
    await wait_status(conn, rid, {"running"})
    with pytest.raises(InvalidTransition):
        await runner.approve(rid, "a")
    with pytest.raises(InvalidTransition):
        await runner.reject(rid, "a", "no")
    assert await wait_status(conn, rid, {"waiting_approval"}) == "waiting_approval"


@steps.step_type("test.hold")
async def _hold(ctx):
    """Runs forever the first time, returns at once when run again."""
    flag = ctx.workdir / "held"
    if not flag.exists():
        flag.write_text("1")
        await asyncio.sleep(60)
    return {}


async def wait_step(conn, run_id, step, status, timeout=5.0):
    async with asyncio.timeout(timeout):
        while step_rows(conn, run_id)[step]["status"] != status:
            await asyncio.sleep(0.01)


async def test_rerun_a_running_step(env):
    conn, _, _, repo, runner = env
    repo.save(wf("hold", "  - {id: x, type: test.hold}\n  - {id: y, type: demo.sleep, needs: [x], "
                                 "params: {seconds: 0, ticks: 1}}\n"), types())
    rid = await runner.start("hold", None)
    await wait_step(conn, rid, "x", "running")
    await asyncio.sleep(0.05)
    await runner.rerun_from(rid, "x")
    assert await wait_status(conn, rid, {"succeeded", "failed", "cancelled"}) == "succeeded"


async def test_rerun_after_cancel_runs_parallel_steps_too(env):
    conn, _, _, repo, runner = env
    repo.save(wf("par", "  - {id: a, type: test.hold}\n  - {id: b, type: test.hold}\n"
                               "  - {id: c, type: demo.sleep, needs: [a, b], params: {seconds: 0, ticks: 1}}\n"), types())
    rid = await runner.start("par", None)
    await wait_step(conn, rid, "b", "running")
    await asyncio.sleep(0.05)
    await runner.cancel(rid)
    await runner.rerun_from(rid, "a")
    assert await wait_status(conn, rid, {"succeeded", "failed", "cancelled"}) == "succeeded"
    assert {r["status"] for r in step_rows(conn, rid).values()} == {"succeeded"}


async def test_rerun_respects_budget(env):
    from sma.workflow.runner import InvalidTransition
    conn, _, store, repo, runner = env
    repo.save(LINEAR, types())
    store.set("global", None, "budget.monthly_cap_usd", 0)
    rid = await runner.start("lin", None)
    with pytest.raises(InvalidTransition, match="budget"):
        await runner.rerun_from(rid, "a")
    assert conn.execute("select status from run where id=?", (rid,)).fetchone()["status"] == "blocked_budget"
    store.set("global", None, "budget.monthly_cap_usd", 5)
    await runner.rerun_from(rid, "a")
    assert await wait_status(conn, rid, {"succeeded", "blocked_budget"}) == "succeeded"


@steps.step_type("test.limit_then_error")
async def _limit_then_error(ctx):
    n = ctx.workdir / "n"
    i = int(n.read_text()) if n.exists() else 0
    n.write_text(str(i + 1))
    if i == 0:
        raise RetryLater(datetime.now(timezone.utc), "usage limit")
    if i == 1:
        raise RuntimeError("transient")
    return {}


async def test_usage_limit_does_not_use_up_retries(env):
    conn, _, _, repo, runner = env
    repo.save(wf("le", "  - {id: x, type: test.limit_then_error, retries: 1}\n"), types())
    rid = await runner.start("le", None)
    await wait_status(conn, rid, {"waiting_limit"})
    await runner.tick_retries(datetime.now(timezone.utc) + timedelta(seconds=1))
    assert await wait_status(conn, rid, {"succeeded", "failed"}) == "succeeded"


@steps.step_type("test.draft")
async def _draft(ctx):
    with (ctx.run_dir / "notes").open("a") as f:
        f.write("|".join(ctx.feedback) + "\n")
    return {}


@steps.step_type("test.critic")
async def _critic(ctx):
    if ctx.auto_reruns < int(ctx.params.get("times", 1)):
        return {"rerun_from": "draft", "rerun_note": f"note {ctx.auto_reruns + 1}",
                "rerun_optional": bool(ctx.params.get("optional"))}
    return {"reruns": ctx.auto_reruns}


CRITIC = wf("critic", """  - {id: draft, type: test.draft}
  - {id: critic, type: test.critic, needs: [draft], params: {times: 2}}
  - {id: after, type: demo.sleep, needs: [critic], params: {seconds: 0, ticks: 1}}
""")


async def test_step_can_send_the_run_back_with_feedback(env):
    from sma import paths
    conn, _, _, repo, runner = env
    repo.save(CRITIC, types())
    rid = await runner.start("critic", None)
    assert await wait_status(conn, rid, {"succeeded", "failed"}) == "succeeded"
    notes = (paths.runs_dir() / str(rid) / "notes").read_text().splitlines()
    assert notes == ["", "note 1", "note 2"]
    assert '"reruns": 2' in step_rows(conn, rid)["critic"]["output_json"]
    await runner.rerun_from(rid, "draft")  # a rerun by the user starts with a clean slate
    await asyncio.sleep(0.02)
    assert await wait_status(conn, rid, {"succeeded", "failed"}) == "succeeded"
    assert (paths.runs_dir() / str(rid) / "notes").read_text().splitlines()[3] == ""


@steps.step_type("test.wants")
async def _wants(ctx):
    """Sends the run back `times` times, and writes down what it saw."""
    with (ctx.run_dir / "seen").open("a") as f:
        f.write(f"{ctx.step_id}:{ctx.auto_reruns}:{'|'.join(ctx.feedback)}\n")
    if ctx.auto_reruns < int(ctx.params.get("times", 1)):
        return {"rerun_from": ctx.params["to"], "rerun_note": f"{ctx.step_id} note"}
    return {}


async def test_a_later_step_clears_what_the_steps_before_it_had_asked_for(env):
    from sma import paths
    conn, _, _, repo, runner = env
    repo.save(wf("two", """  - {id: draft, type: test.wants, params: {times: 0}}
  - {id: voice, type: test.wants, needs: [draft], params: {to: draft}}
  - {id: qc, type: test.wants, needs: [voice], params: {to: draft}}
"""), types())
    rid = await runner.start("two", None)
    assert await wait_status(conn, rid, {"succeeded", "failed"}) == "succeeded"
    seen = (paths.runs_dir() / str(rid) / "seen").read_text().splitlines()
    assert [s for s in seen if s.startswith("draft")] == ["draft:0:", "draft:0:voice note", "draft:0:qc note", "draft:0:qc note|voice note"]
    assert [s for s in seen if s.startswith("voice")] == ["voice:0:", "voice:1:", "voice:0:", "voice:1:"]


async def test_engine_stop_leaves_the_step_to_be_picked_up_again(env):
    conn, bus, store, repo, runner = env
    repo.save(wf("stop", "  - {id: x, type: test.hold}\n"), types())
    rid = await runner.start("stop", None)
    await wait_step(conn, rid, "x", "running")
    await asyncio.sleep(0.05)
    conn.execute("update run set status='cancelled' where id=?", (rid,))  # keeps this runner from going on
    runner._tasks[(rid, "x")].cancel()
    await runner.wait_idle()
    conn.execute("update run set status='running' where id=?", (rid,))
    assert step_rows(conn, rid)["x"]["status"] == "running"
    await Runner(conn, bus, store, repo, backoff_base=0).resume_incomplete()
    assert await wait_status(conn, rid, {"succeeded", "failed", "cancelled"}) == "succeeded"


async def test_approval_and_rerun_move_the_content_row(env):
    conn, _, _, repo, runner = env
    repo.save(GATED, types())

    async def status_after(action):
        rid = await runner.start("gated", None)
        await wait_status(conn, rid, {"waiting_approval"})
        conn.execute("insert or ignore into platform(id, key, name) values (1, 'p', 'P')")
        conn.execute("insert or ignore into account(id, platform_id, handle) values (1, 1, 'h')")
        conn.execute("insert or ignore into channel(id, account_id, name) values (1, 1, 'c')")
        conn.execute("insert into content(channel_id, run_id, status) values (1, ?, 'needs_review')", (rid,))
        await action(rid)
        return conn.execute("select status from content where run_id=?", (rid,)).fetchone()["status"]
    assert await status_after(lambda r: runner.approve(r, "a")) == "ready"
    assert await status_after(lambda r: runner.reject(r, "a", "no")) == "rejected"
    assert await status_after(lambda r: runner.rerun_from(r, "a")) == "draft"


async def test_auto_rerun_stops_at_the_video_budget(env):
    conn, _, store, repo, runner = env
    repo.save(CRITIC, types())
    store.set("global", None, "budget.per_video_cap_usd", 0)
    rid = await runner.start("critic", None)
    assert await wait_status(conn, rid, {"succeeded", "failed"}) == "failed"  # its output is not usable
    assert step_rows(conn, rid)["critic"]["error"] == "note 1"
    repo.save(CRITIC.replace("times: 2", "times: 2, optional: true"), types())
    rid = await runner.start("critic", None)
    assert await wait_status(conn, rid, {"succeeded", "failed"}) == "succeeded"


@pytest.mark.parametrize("mode,expected", [("review", "waiting_approval"), ("auto", "succeeded")])
async def test_config_gate_resolves(env, mode, expected):
    conn, _, store, repo, runner = env
    repo.save(wf("g", '  - {id: a, type: demo.sleep, gate: "config:autonomy.publish_mode=review", '
                      "params: {seconds: 0, ticks: 1}}\n"), types())
    store.set("global", None, "autonomy.publish_mode", mode)
    rid = await runner.start("g", None)
    assert await wait_status(conn, rid, {"succeeded", "failed", "waiting_approval"}) == expected


def test_bad_config_gate_is_rejected(env):
    from sma.workflow.defs import WorkflowError
    with pytest.raises(WorkflowError, match="gate"):
        env[3].save(wf("g", '  - {id: a, type: demo.sleep, gate: "config:nope.key=1"}\n'), types())
