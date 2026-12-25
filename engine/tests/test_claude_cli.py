import asyncio
import os
import stat
import sys
from pathlib import Path

import pytest

from sma.agents.claude_cli import ClaudeSession, UsageLimited, parse_reset
from sma.agents.terminals import TerminalHub
from sma.events import EventBus
from sma.workflow.errors import StepFailed

FIXTURE = Path(__file__).parent / "fixtures" / "fake_claude.py"


@pytest.fixture
def fake_bin(tmp_path, monkeypatch):
    b = tmp_path / "bin"
    b.mkdir()
    exe = b / "claude"
    exe.write_text(f"#!/bin/sh\nexec {sys.executable} {FIXTURE} \"$@\"\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{b}:/usr/bin:/bin")
    return b


@pytest.fixture
def hub(conn):
    return TerminalHub(EventBus(conn))


async def test_session_ok_parses_result_and_cost(fake_bin, hub, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "ok")
    res = await ClaudeSession(hub, "hi", tmp_path, "sonnet", ["Read"]).run(None)
    assert res.text == "DONE" and res.cost_usd == 0.01 and not res.is_error and res.session_id == "s1"
    assert hub.get(res.terminal_id) is not None


async def test_usage_limit_sets_retry_at(fake_bin, hub, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "limit")
    with pytest.raises(UsageLimited) as e:
        await ClaudeSession(hub, "hi", tmp_path, "sonnet", []).run(None)
    assert e.value.retry_at.astimezone().hour == 17


async def test_error_result_fails_step(fake_bin, hub, tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "error")
    with pytest.raises(StepFailed, match="login"):
        await ClaudeSession(hub, "hi", tmp_path, "sonnet", []).run(None)


async def test_claude_missing_binary(hub, tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(StepFailed, match="claude CLI not found"):
        await ClaudeSession(hub, "hi", tmp_path, "sonnet", []).run(None)


def test_parse_reset_variants():
    assert parse_reset("limit reached ∙ resets 5pm").astimezone().hour == 17
    assert parse_reset("resets at 10:30am").astimezone().minute == 30
    assert parse_reset("Claude AI usage limit reached|1900000000").timestamp() == 1900000000
    assert parse_reset("usage limit reached") is not None  # fallback now + 30 min


async def test_terminal_replay_buffer(hub, tmp_path):
    t = await hub.open(["/bin/echo", "early-output"], tmp_path, {}, "echo", interactive=False)
    await t.wait()
    chunks = [c async for c in t.subscribe()]
    assert b"early-output" in b"".join(chunks)


async def test_interactive_terminal_write_echo(hub, tmp_path):
    t = await hub.open(["/bin/cat"], tmp_path, {}, "cat", interactive=True)
    t.write(b"hello-pty\n")
    got = b""
    it = t.subscribe()
    while b"hello-pty" not in got:
        got += await asyncio.wait_for(anext(it), 2)
    t.close()
    assert b"hello-pty" in got


async def test_demo_claude_step_reports_progress(fake_bin, conn, monkeypatch):
    """The fake claude calls `sma progress` → API; here we only check the step wiring returns the result."""
    from sma.config.schema import AppConfig
    from sma.workflow import steps
    monkeypatch.setenv("FAKE_MODE", "ok")
    TerminalHub(EventBus(conn))
    conn.execute("insert into workflow(name, version, yaml, is_current) values ('w', 1, 'x', 1)")
    conn.execute("insert into run(workflow_id, status) values (1, 'running')")
    conn.execute("insert into step_run(run_id, step_id, type, status) values (1, 'agent', 'demo.claude', 'running')")
    ctx = steps.StepContext(conn=conn, bus=EventBus(conn), run_id=1, step_id="agent", step_run_id=1, channel_id=None,
                            params={}, inputs={}, config=AppConfig())
    out = await steps.registry()["demo.claude"](ctx)
    assert out["text"] == "DONE"
    assert conn.execute("select sum(usd) s from cost_entry").fetchone()["s"] == 0.01
    assert "hello from fake" in [r["line"] for r in conn.execute("select line from step_log")]


async def test_terminal_starts_with_requested_size(hub, tmp_path):
    t = await hub.open(["/bin/stty", "size"], tmp_path, {}, "stty", interactive=True, size=(97, 31))
    await t.wait()
    assert b"31 97" in b"".join([c async for c in t.subscribe()])
