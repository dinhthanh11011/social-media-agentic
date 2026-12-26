"""Build a skill or code proposal: an agent edits a worktree on branch proposal/<id>, the app commits it and runs the tests."""
import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from .gitops import Repo, forbidden

log = logging.getLogger(__name__)
TAIL = 4000
# No shell: the agent only edits files. Its code runs later, in a sandbox, when the app runs the tests.
TOOLS = ["Read", "Edit", "Write", "Glob", "Grep"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Builder:
    def __init__(self, conn, bus, repo: Repo, home: Path, editor, tester, allowed=lambda: True):
        self.conn, self.bus, self.repo, self.home = conn, bus, repo, Path(home)
        self.editor, self.tester, self.allowed = editor, tester, allowed
        self.lock = asyncio.Lock()

    def path(self, pid: int) -> Path:
        return self.home / "worktrees" / f"p{pid}"

    def _set(self, pid: int, **cols) -> None:
        cols["updated_at"] = _now()
        self.conn.execute(f"update proposal set {', '.join(f'{k}=?' for k in cols)} where id=?", (*cols.values(), pid))
        r = self.conn.execute("select id, kind, title, status from proposal where id=?", (pid,)).fetchone()
        self.bus.publish("proposal.updated", dict(r))

    async def build(self, pid: int) -> None:
        async with self.lock:
            r = self.conn.execute("select * from proposal where id=?", (pid,)).fetchone()
            if r is None or r["kind"] not in ("skill", "code") or r["status"] not in ("idea", "pending", "failed"):
                raise ValueError(f"proposal {pid} cannot be built now")
            branch, wt = f"proposal/{pid}", self.path(pid)
            if not self.allowed():
                self._set(pid, status="failed", error="the monthly budget is used up: build it next month or raise the budget")
                return
            self._set(pid, status="building", error=None, test_output=None, branch=branch)
            try:
                await self._build(r, branch, wt)
            except Exception as e:  # noqa: BLE001 - a failed build is a state of the proposal, not an engine error
                log.exception("building proposal %s failed", pid)
                self._set(pid, status="failed", error=f"the build stopped: {e}"[:500])

    async def _build(self, r, branch: str, wt: Path) -> None:
        pid = r["id"]
        base = await self.repo.head("main")
        await self.repo.worktree(branch, wt, "main")
        src = json.loads(r["source_json"] or "{}")
        from ..agents.json_agent import render
        prompt = render("improve", {"title": r["title"], "summary": r["summary"] or "",
                                    "sources": ", ".join(src.get("sources") or []) or "none"})
        cost = await self.editor(prompt, wt)
        if cost:
            self.conn.execute("insert into cost_entry(channel_id, provider, units, usd) values (null, 'claude', 1, ?)", (cost,))
        if not await self.repo.commit_all(wt, f"proposal {pid}: {r['title']}"[:120]):
            self._set(pid, status="failed", base_commit=base, error="nothing changed: the agent made no edit")
            return
        changed = await self.repo.changed(base, branch)
        diff = await self.repo.diff(base, branch)
        if bad := forbidden(changed):
            self._set(pid, status="failed", base_commit=base, diff=diff,
                      error="it changes files a rollback cannot undo: " + ", ".join(bad))
            return
        ok, out = await self.tester(wt, changed)
        self._set(pid, status="ready" if ok else "failed", base_commit=base, diff=diff, test_output=out[-TAIL:],
                  error=None if ok else "the tests failed on the branch")


class ClaudeEditor:
    """Edits the worktree with the Claude CLI: file tools and the engine tests only, none of the user's plugins or MCP servers."""
    def __init__(self, store):
        self.store = store

    async def __call__(self, prompt: str, cwd: Path) -> float:
        from ..agents.claude_cli import ClaudeSession
        from ..agents.terminals import TerminalHub
        if TerminalHub.instance is None:
            raise RuntimeError("the agent terminals are not running")
        by_step = self.store.resolve().values.models.by_step
        res = await ClaudeSession(TerminalHub.instance, prompt, cwd, by_step.get("improve") or by_step["default"], TOOLS,
                                  title="build a proposal", lean=True).run(None)
        return res.cost_usd or 0.0


def profile(worktree: Path) -> str:
    """sandbox-exec rules for the tests of a proposal: no network, and writes only in the worktree, temp folders and tool caches."""
    home = Path.home()
    allowed = [worktree, "/private/tmp", "/private/var/folders", home / ".cache", home / ".cargo", home / "Library" / "Caches",
               home / "Library" / "Developer"]
    paths = " ".join(f'(subpath "{p}")' for p in allowed)
    return ('(version 1)(allow default)(deny network-outbound (remote ip))(allow network-outbound (remote ip "localhost:*"))'
            "(deny file-write*)"
            f'(allow file-write* {paths} (subpath "/dev"))')  # /dev: terminals the tests open


def test_steps(cwd: Path, changed: list[str]) -> list[tuple[list[str], Path, dict]]:
    """What to run for a change, each wrapped in the sandbox, with an environment that carries no app secrets."""
    keep = ("PATH", "HOME", "USER", "LANG", "TMPDIR", "SHELL")
    env = {k: v for k, v in os.environ.items() if k in keep} | {"UV_OFFLINE": "1", "CARGO_NET_OFFLINE": "true"}
    steps = [(["uv", "run", "pytest", "-q"], cwd / "engine")]
    if any(p.startswith("apps/") for p in changed):
        steps.append((["swift", "test"], cwd / "apps" / "studio"))
    if any(p.startswith("skills/scene-kit/") for p in changed):
        steps.append((["cargo", "build", "--offline"], cwd / "skills" / "scene-kit"))
    return [(["sandbox-exec", "-p", profile(cwd), *argv], where, env) for argv, where in steps]


async def run_tests(cwd: Path, changed: list[str]) -> tuple[bool, str]:
    """Engine tests always; Studio tests and the renderer build when those changed. Output is the tail of what ran."""
    out = []
    for argv, where, env in test_steps(cwd, changed):
        shown = " ".join(argv[3:])
        p = await asyncio.create_subprocess_exec(*argv, cwd=where, env=env, stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.STDOUT)
        try:
            text, _ = await asyncio.wait_for(p.communicate(), timeout=1800)
        except asyncio.TimeoutError:
            p.kill()
            return False, "\n".join(out + [f"{shown}: still running after 30 minutes"])
        out.append(f"$ {shown}\n{text.decode(errors='replace')[-TAIL:]}")
        if p.returncode:
            return False, "\n".join(out)
    return True, "\n".join(out)
