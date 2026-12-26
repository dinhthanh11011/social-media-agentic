"""One structured question to the Claude CLI outside a run: a fixed schema, its cost booked to the channel (or the app)."""
from pathlib import Path

import jsonschema

from ..agents.claude_cli import ClaudeSession
from ..agents.json_agent import load_schema
from ..agents.terminals import TerminalHub
from ..publish.base import NeedsHuman
from ..workflow.errors import RetryLater


class ClaudeAsker:
    def __init__(self, conn, store, step: str, schema: str, system: str, workdir: Path, tools: list[str] | None = None,
                 title: str = ""):
        self.conn, self.store, self.step, self.schema_name = conn, store, step, schema
        self.system, self.workdir, self.tools, self.title = system, Path(workdir), tools or [], title or step

    async def ask(self, prompt: str, channel_id: int | None = None) -> dict:
        if TerminalHub.instance is None:
            raise NeedsHuman("the agent terminals are not running")
        by_step = self.store.resolve(channel_id=channel_id).values.models.by_step
        schema = load_schema(self.schema_name)
        self.workdir.mkdir(parents=True, exist_ok=True)
        try:
            res = await ClaudeSession(TerminalHub.instance, prompt, self.workdir, by_step.get(self.step) or by_step["default"],
                                      self.tools, title=self.title, schema=schema, system=self.system).run(None)
        except RetryLater:
            raise
        except Exception as e:  # noqa: BLE001 - a broken agent run waits for a person, it does not stop the engine
            raise NeedsHuman(f"the {self.step} agent failed: {e}"[:300]) from e
        if res.cost_usd:
            self.conn.execute("insert into cost_entry(channel_id, provider, units, usd) values (?, 'claude', 1, ?)",
                              (channel_id, res.cost_usd))
        try:
            jsonschema.validate(res.data, schema)
        except jsonschema.ValidationError as e:
            raise NeedsHuman(f"the {self.step} agent gave an answer that does not fit: {e.message}"[:300]) from e
        return res.data
