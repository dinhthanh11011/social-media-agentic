"""Step type registry and the context every step receives."""
import asyncio
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable

from .. import paths
from ..config.schema import AppConfig
from ..events import EventBus
from .errors import Cancelled, StepFailed

StepFn = Callable[["StepContext"], Awaitable[dict]]
_REGISTRY: dict[str, StepFn] = {}


def step_type(name: str):
    def deco(fn: StepFn) -> StepFn:
        _REGISTRY[name] = fn
        return fn
    return deco


def registry() -> dict[str, StepFn]:
    from ..agents import demo_step  # noqa: F401 - registers agent step types
    from ..steps import bespoke, character, media, qc, render, research, writing  # noqa: F401
    return dict(_REGISTRY)


@dataclass
class StepContext:
    conn: sqlite3.Connection
    bus: EventBus
    run_id: int
    step_id: str
    step_run_id: int
    channel_id: int | None
    params: dict
    inputs: dict[str, dict]
    config: AppConfig
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)
    on_progress: Callable[[], None] | None = None
    slot_index: int | None = None
    # How often this step has already sent the run back, and what later steps asked this one to change.
    auto_reruns: int = 0
    feedback: list[str] = field(default_factory=list)

    @property
    def workdir(self) -> Path:
        p = paths.runs_dir() / str(self.run_id) / self.step_id
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def run_dir(self) -> Path:
        p = paths.runs_dir() / str(self.run_id)
        p.mkdir(parents=True, exist_ok=True)
        return p

    async def progress(self, pct: float, message: str = "") -> None:
        pct = max(0.0, min(100.0, float(pct)))
        self.conn.execute("update step_run set progress=?, message=? where id=?", (pct, message, self.step_run_id))
        self.bus.publish("step.updated", {"run_id": self.run_id, "step_id": self.step_id,
                                          "step_run_id": self.step_run_id, "progress": pct, "message": message})
        if self.on_progress:
            self.on_progress()

    async def log(self, line: str) -> None:
        self.conn.execute("insert into step_log(step_run_id, line) values (?,?)", (self.step_run_id, line))
        self.bus.publish("step.log", {"run_id": self.run_id, "step_id": self.step_id,
                                      "step_run_id": self.step_run_id, "line": line})

    async def artifact(self, path: Path, kind: str, label: str = "") -> int:
        cur = self.conn.execute(
            "insert into artifact(run_id, step_run_id, kind, label, path) values (?,?,?,?,?)",
            (self.run_id, self.step_run_id, kind, label, str(path)))
        self.bus.publish("artifact.added", {"run_id": self.run_id, "step_id": self.step_id, "id": cur.lastrowid,
                                            "kind": kind, "label": label, "path": str(path)})
        return cur.lastrowid

    async def cost(self, provider: str, usd: float, units: float = 0) -> None:
        self.conn.execute("insert into cost_entry(run_id, channel_id, provider, units, usd) values (?,?,?,?,?)",
                          (self.run_id, self.channel_id, provider, units, usd))

    def check_cancelled(self) -> None:
        if self.cancel_event.is_set():
            raise Cancelled()


@step_type("demo.sleep")
async def demo_sleep(ctx: StepContext) -> dict:
    seconds = float(ctx.params.get("seconds", 1))
    ticks = max(1, int(ctx.params.get("ticks", 5)))
    for i in range(ticks):
        ctx.check_cancelled()
        await asyncio.sleep(seconds / ticks)
        await ctx.progress((i + 1) * 100 / ticks, f"tick {i + 1}/{ticks}")
    note = ctx.workdir / "note.txt"
    note.write_text(f"{ctx.step_id} done after {seconds}s\n")
    await ctx.artifact(note, "text", "note")
    await ctx.log(f"{ctx.step_id}: slept {seconds}s")
    return {"ok": True}


@step_type("demo.fail")
async def demo_fail(ctx: StepContext) -> dict:
    counter = ctx.workdir / "attempts"
    n = int(counter.read_text()) if counter.exists() else 0
    counter.write_text(str(n + 1))
    if n < int(ctx.params.get("times", 1)):
        raise StepFailed(f"planned failure {n + 1}")
    return {"ok": True, "attempts": n + 1}
