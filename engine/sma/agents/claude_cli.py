"""Runs the `claude` CLI headless (stream-json) inside a PTY terminal that Studio can watch."""
import codecs
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ..secrets import engine_token
from ..workflow.errors import RetryLater, StepFailed
from .terminals import TerminalHub

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")
LIMIT = re.compile(r"usage limit|limit reached|resets? (at )?\d{1,2}(:\d\d)?\s?[ap]m", re.I)
RESET_AT = re.compile(r"resets? (?:at )?(\d{1,2})(?::(\d\d))?\s?([ap]m)", re.I)
RESET_EPOCH = re.compile(r"limit reached\|(\d{9,})", re.I)
API_PORT = int(os.environ.get("SMA_PORT", "8765"))


class UsageLimited(RetryLater):
    pass


@dataclass
class AgentResult:
    text: str
    is_error: bool
    cost_usd: float
    session_id: str
    terminal_id: str
    data: dict | None = None  # the structured output, when a schema was given


def _plain(line: str) -> str:
    return ANSI.sub("", line).replace("\r", "")


def parse_reset(text: str) -> datetime:
    m = RESET_EPOCH.search(text)
    if m:
        return datetime.fromtimestamp(int(m.group(1)), tz=timezone.utc)
    m = RESET_AT.search(text)
    now = datetime.now().astimezone()
    if m:
        h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0)
        at = now.replace(hour=h, minute=int(m.group(2) or 0), second=0, microsecond=0)
        if at <= now:
            at += timedelta(days=1)
        return at.astimezone(timezone.utc)
    return (now + timedelta(minutes=30)).astimezone(timezone.utc)


class ClaudeSession:
    def __init__(self, hub: TerminalHub, prompt: str, cwd: Path, model: str, allowed_tools: list[str],
                 append_system: str = "", env: dict | None = None, title: str = "",
                 schema: dict | None = None, system: str = "", lean: bool = False):
        self.hub, self.prompt, self.cwd, self.model = hub, prompt, Path(cwd), model
        self.allowed_tools, self.append_system = allowed_tools, append_system
        self.env, self.title = env or {}, title or "claude"
        self.schema, self.system, self.lean = schema, system, lean or bool(schema)

    def argv(self, exe: str) -> list[str]:
        a = [exe, "-p", self.prompt, "--output-format", "stream-json", "--verbose", "--model", self.model]
        if self.allowed_tools:
            a += ["--allowedTools", *self.allowed_tools]
        if self.append_system:
            a += ["--append-system-prompt", self.append_system]
        if self.lean:
            # Only the tools it was given, none of the user's plugins, hooks, MCP servers or CLAUDE.md.
            a += ["--safe-mode", "--strict-mcp-config", "--no-session-persistence",
                  "--tools", ",".join(t.split("(")[0] for t in self.allowed_tools)]
        if self.schema:
            a += ["--json-schema", json.dumps(self.schema, ensure_ascii=False)]
        if self.system:
            a += ["--system-prompt", self.system]
        return a

    async def run(self, ctx=None) -> AgentResult:
        path = self.env.get("PATH", os.environ.get("PATH", ""))
        exe = shutil.which("claude", path=path)
        if not exe:
            raise StepFailed("claude CLI not found on PATH; install Claude Code and run `claude` once to log in")
        venv_bin = str(Path(sys.executable).parent)
        env = {"PATH": f"{venv_bin}:{path}", **self.env}
        if self.lean:
            env |= {"SMA_TOKEN": ""}  # it has no business with the engine
        else:
            env |= {"SMA_API": f"http://127.0.0.1:{API_PORT}", "SMA_TOKEN": engine_token(), **self.env}
        if ctx is not None:
            env |= {"SMA_RUN_ID": str(ctx.run_id), "SMA_STEP_ID": ctx.step_id}
        self.cwd.mkdir(parents=True, exist_ok=True)
        term = await self.hub.open(self.argv(exe), self.cwd, env, self.title, interactive=False)
        try:
            return await self._follow(term, ctx)
        finally:
            term.close()  # a cancelled step must not leave claude working and spending

    async def _follow(self, term, ctx) -> AgentResult:
        if ctx is not None:
            await ctx.log(f"agent terminal {term.id}: {self.title}")
            ctx.bus.publish("step.terminal", {"run_id": ctx.run_id, "step_id": ctx.step_id, "terminal_id": term.id})
        result: dict | None = None
        raw = ""
        pending = ""
        decoder = codecs.getincrementaldecoder("utf-8")("replace")  # a read can end inside a character
        async for chunk in term.subscribe():
            *lines, pending = (pending + decoder.decode(chunk)).split("\n")
            for line in map(_plain, lines):
                raw += line + "\n"
                result = await self._handle(line, ctx) or result
        if pending:
            raw += _plain(pending)
            result = await self._handle(_plain(pending), ctx) or result
        await term.wait()
        if result is None:
            if LIMIT.search(raw):
                raise UsageLimited(parse_reset(raw), "Claude usage limit reached")
            raise StepFailed(f"claude exited {term.exit_code} without a result: {raw.strip()[-400:]}")
        text, usd = str(result.get("result", "")), float(result.get("total_cost_usd") or 0)
        if ctx is not None and usd:
            await ctx.cost("claude", usd)  # a failed answer is paid for too
        if result.get("is_error"):
            if LIMIT.search(text):
                raise UsageLimited(parse_reset(text), "Claude usage limit reached")
            raise StepFailed(f"claude error: {text[:400]}")
        return AgentResult(text, False, usd, str(result.get("session_id", "")), term.id, result.get("structured_output"))

    async def _handle(self, line: str, ctx) -> dict | None:
        line = line.strip()
        if not line.startswith("{"):
            return None
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            return None
        if ev.get("type") == "assistant" and ctx is not None:
            for part in ev.get("message", {}).get("content", []):
                if part.get("type") == "text" and part.get("text", "").strip():
                    await ctx.log(part["text"].strip()[:2000])
                elif part.get("type") == "tool_use":
                    await ctx.log(f"→ {part.get('name')} {json.dumps(part.get("input", {}), ensure_ascii=False)[:300]}")
        return ev if ev.get("type") == "result" else None
