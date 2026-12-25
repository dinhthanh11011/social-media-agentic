import json

import pytest

from sma import repo
from sma.agents import json_agent
from sma.agents.claude_cli import AgentResult
from sma.agents.terminals import TerminalHub
from sma.config.schema import AppConfig
from sma.events import EventBus
from sma.workflow.steps import StepContext


@pytest.fixture
def make_ctx(conn):
    plat = repo.ensure_platform(conn, "tiktok", "TikTok")
    acc = repo.create_account(conn, plat.id, "@why.daily", "Why")
    ch = repo.create_channel(conn, acc.id, "Why?", "everyday science", {"tone": "curious", "banned_words": "delve"}, {})
    wf = conn.execute("insert into workflow(name, version, yaml, is_current) values ('w', 1, '', 1)").lastrowid

    def make(step="s", inputs=None, config=None, params=None, run_id=None, **kw):
        rid = run_id or conn.execute("insert into run(workflow_id, channel_id, status) values (?,?,'running')", (wf, ch.id)).lastrowid
        conn.execute("insert into step_run(run_id, step_id, type, status) values (?,?,?,'running')", (rid, step, step))
        sid = conn.execute("select max(id) from step_run").fetchone()[0]
        return StepContext(conn=conn, bus=EventBus(conn), run_id=rid, step_id=step, step_run_id=sid, channel_id=ch.id,
                           params=params or {}, inputs=inputs or {}, config=config or AppConfig(), **kw)
    return make


@pytest.fixture
def agent(conn, monkeypatch):
    """Answers each claude call with the next item of `agent.answers`; `agent.calls` keeps what was asked."""
    class Fake:
        answers: list = []
        calls: list = []

        def __init__(self, hub, prompt, cwd, model, allowed_tools, **kw):
            Fake.calls.append({"prompt": prompt, "model": model, "tools": allowed_tools, **kw})

        async def run(self, ctx):
            return AgentResult("", False, 0.01, "s", "t", json.loads(json.dumps(Fake.answers.pop(0))))
    Fake.answers, Fake.calls = [], []
    monkeypatch.setattr(json_agent, "ClaudeSession", Fake)
    monkeypatch.setattr(TerminalHub, "instance", TerminalHub(EventBus(conn)))
    return Fake
