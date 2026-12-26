"""Executes workflow runs: DAG scheduling, gates, retries, rerun, resume, slots, usage limits."""
import asyncio
import json
import sqlite3
from datetime import datetime, timezone

from .. import budget
from ..config.store import ConfigStore
from ..events import EventBus
from .defs import StepDef, WorkflowDef, WorkflowRepo, topo_order
from .errors import Cancelled, RetryLater
from .steps import StepContext, registry

DONE = {"succeeded", "skipped"}
MAX_AUTO_RERUNS = 5
TERMINAL_RUN = {"succeeded", "failed", "cancelled", "blocked_budget"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class InvalidTransition(Exception):
    pass


class Slot:
    """A pool of numbered slots (index used e.g. for per-slot render target dirs)."""

    def __init__(self, n: int):
        self.free: asyncio.Queue[int] = asyncio.Queue()
        for i in range(n):
            self.free.put_nowait(i)

    async def acquire(self) -> int:
        return await self.free.get()

    def release(self, i: int) -> None:
        self.free.put_nowait(i)


class Runner:
    def __init__(self, conn: sqlite3.Connection, bus: EventBus, store: ConfigStore, workflows: WorkflowRepo,
                 backoff_base: float = 2.0):
        self.conn, self.bus, self.store, self.workflows = conn, bus, store, workflows
        self.backoff_base = backoff_base
        g = store.resolve().values
        self.slots: dict[str, Slot] = {"renders": Slot(g.limits.renders), "browsers": Slot(g.limits.browsers),
                                       "agents": Slot(g.models.concurrency)}
        self._tasks: dict[tuple[int, str], asyncio.Task] = {}
        self._cancel: dict[tuple[int, str], asyncio.Event] = {}
        self._locks: dict[int, asyncio.Lock] = {}

    # ---- public API -------------------------------------------------------------------------------------
    async def start(self, workflow_name: str, channel_id: int | None, params: dict | None = None) -> int:
        wf_id, wf = self.workflows.current(workflow_name)
        cfg = self.store.resolve(channel_id=channel_id).values
        ok = budget.check(self.conn, cfg, channel_id, self.store.resolve().values)
        status = "queued" if ok else "blocked_budget"
        if workflow_name == "make_video" and channel_id and "experiment" not in (params or {}):
            from ..insights import experiments
            if tag := experiments.assign(self.conn, channel_id):
                params = {**(params or {}), "experiment": tag}
        cur = self.conn.execute("insert into run(workflow_id, channel_id, status, params_json) values (?,?,?,?)",
                                (wf_id, channel_id, status, json.dumps(params or {})))
        run_id = cur.lastrowid
        for s in wf.steps:
            self.conn.execute("insert into step_run(run_id, step_id, type, status) values (?,?,?,?)",
                              (run_id, s.id, s.type, "pending"))
        self._emit_run(run_id)
        if ok:
            self._kick(run_id)
        return run_id

    def _require(self, run_id: int, step_id: str, status: str) -> None:
        r = self.conn.execute("select status from step_run where run_id=? and step_id=?", (run_id, step_id)).fetchone()
        if r is None or r["status"] != status:
            raise InvalidTransition(f"step {step_id} is {r['status'] if r else 'missing'}, not {status}")

    async def approve(self, run_id: int, step_id: str) -> None:
        self._require(run_id, step_id, "waiting_approval")
        self._set_step(run_id, step_id, status="succeeded")
        self._set_content(run_id, "needs_review", "ready")
        self._kick(run_id)

    def _set_content(self, run_id: int, old: str, new: str) -> None:
        self.conn.execute("update content set status=? where run_id=? and status=?", (new, run_id, old))

    async def reject(self, run_id: int, step_id: str, reason: str) -> None:
        self._require(run_id, step_id, "waiting_approval")
        self._set_step(run_id, step_id, status="cancelled", error=f"rejected: {reason}", finished_at=now_iso())
        self._set_content(run_id, "needs_review", "rejected")
        await self.cancel(run_id, error=f"rejected at {step_id}: {reason}")

    async def cancel(self, run_id: int, error: str | None = None) -> None:
        for (rid, sid), ev in list(self._cancel.items()):
            if rid == run_id:
                ev.set()
        for (rid, sid), t in list(self._tasks.items()):
            if rid == run_id:
                t.cancel()
        for r in self.conn.execute("select step_id from step_run where run_id=? and status in "
                                   "('pending','running','waiting_approval','waiting_limit')", (run_id,)).fetchall():
            self._set_step(run_id, r["step_id"], status="cancelled", finished_at=now_iso())
        self._set_run(run_id, status="cancelled", error=error, finished_at=now_iso())

    async def rerun_from(self, run_id: int, step_id: str, auto: dict | None = None) -> None:
        c = self.conn.execute("select status from content where run_id=? and status in ('scheduled','publishing','published')",
                              (run_id,)).fetchone()
        if c:  # its posts would go out with a video nobody reviewed
            raise InvalidTransition(f"this video is {c['status']}: cancel its posts in the calendar before making it again")
        channel_id = self.conn.execute("select channel_id from run where id=?", (run_id,)).fetchone()["channel_id"]
        cfg = self.store.resolve(channel_id=channel_id).values
        if not budget.check(self.conn, cfg, channel_id, self.store.resolve().values):
            raise InvalidTransition("the monthly budget is used up; raise it in Settings to run this again")
        self._set_auto(run_id, auto or {})
        await self._reset_from(run_id, step_id)

    async def redo(self, run_id: int, step_id: str, note: str) -> None:
        """A person sends the run back to `step_id` with a note, through the same path a later check uses."""
        if step_id not in {s.id for s in self._wf_for_run(run_id).steps}:
            raise InvalidTransition(f"this run has no step {step_id}")
        await self.rerun_from(run_id, step_id, {"notes": {step_id: {"person": note}}} if note.strip() else None)

    def _auto(self, run_id: int) -> dict:
        r = self.conn.execute("select params_json from run where id=?", (run_id,)).fetchone()
        return json.loads(r["params_json"]).get("_auto", {})

    def _set_auto(self, run_id: int, auto: dict) -> None:
        r = self.conn.execute("select params_json from run where id=?", (run_id,)).fetchone()
        self.conn.execute("update run set params_json=? where id=?",
                          (json.dumps({**json.loads(r["params_json"]), "_auto": auto}), run_id))

    def _send_back(self, run_id: int, step: StepDef, out: dict, cfg) -> bool:
        """A step's output may ask for `rerun_from` (an earlier step) with a `rerun_note` for it."""
        target, wf = out.get("rerun_from"), self._wf_for_run(run_id)
        if not target or step.id not in _descendants(wf, target):
            return False
        spent = self.conn.execute("select coalesce(sum(usd),0) s from cost_entry where run_id=?", (run_id,)).fetchone()["s"]
        auto = self._auto(run_id)
        counts, notes = auto.setdefault("counts", {}), auto.setdefault("notes", {})
        if spent >= cfg.budget.per_video_cap_usd or counts.get(step.id, 0) >= MAX_AUTO_RERUNS:
            return False
        counts[step.id] = counts.get(step.id, 0) + 1
        # What the steps in between had asked for was about the old version; they judge the new one from the start.
        between = set(_descendants(wf, target)) - set(_descendants(wf, step.id))
        for sid in between:
            counts.pop(sid, None)
            if sid != target:
                notes.pop(sid, None)
        notes[target] = {k: v for k, v in notes.get(target, {}).items() if k not in between} | {step.id: out.get("rerun_note", "")}
        self._set_auto(run_id, auto)
        # The step stays "running" until the reset, so nothing after it can start in between.
        asyncio.get_running_loop().create_task(self._reset_from(run_id, target))
        return True

    async def _reset_from(self, run_id: int, step_id: str) -> None:
        wf = self._wf_for_run(run_id)
        async with self._locks.setdefault(run_id, asyncio.Lock()):
            targets = set(_descendants(wf, step_id))
            # Steps stopped by a cancel run again too, or the steps that wait for them never would.
            targets |= {r["step_id"] for r in self.conn.execute(
                "select step_id from step_run where run_id=? and status='cancelled'", (run_id,))}
            old = [t for (rid, sid), t in self._tasks.items() if rid == run_id and sid in targets]
            for t in old:
                t.cancel()
            await asyncio.gather(*old, return_exceptions=True)  # their last write must come before the reset
            for sid in targets:
                self.conn.execute(
                    "update step_run set status='pending', progress=0, message='', output_json=null, error=null, "
                    "attempts=0, retry_at=null, started_at=null, finished_at=null where run_id=? and step_id=?",
                    (run_id, sid))
                self.conn.execute("delete from artifact where step_run_id in (select id from step_run where run_id=? and step_id=?)",
                                  (run_id, sid))  # the step deletes or replaces those files
                self._emit_step(run_id, sid)
            for old_status in ("needs_review", "ready", "rejected"):
                self._set_content(run_id, old_status, "draft")
            self._set_run(run_id, status="queued", error=None, finished_at=None)
        self._kick(run_id)

    async def resume_incomplete(self) -> None:
        self.conn.execute("update step_run set status='pending', progress=0, attempts=max(0, attempts-1) "
                          "where status='running'")
        for r in self.conn.execute("select id from run where status in ('queued','running')").fetchall():
            self._kick(r["id"])

    async def tick_retries(self, now: datetime) -> None:
        rows = self.conn.execute("select run_id, step_id, retry_at from step_run where status='waiting_limit'").fetchall()
        for r in rows:
            if r["retry_at"] and datetime.fromisoformat(r["retry_at"]) <= now:
                self._set_step(r["run_id"], r["step_id"], status="pending", retry_at=None)
                self._set_run(r["run_id"], status="queued", retry_at=None)
                self._kick(r["run_id"])

    async def wait_idle(self) -> None:
        while self._tasks:
            await asyncio.gather(*list(self._tasks.values()), return_exceptions=True)

    # ---- scheduling -------------------------------------------------------------------------------------
    def _kick(self, run_id: int) -> None:
        asyncio.get_running_loop().create_task(self._drive(run_id))

    def _wf_for_run(self, run_id: int) -> WorkflowDef:
        r = self.conn.execute("select workflow_id from run where id=?", (run_id,)).fetchone()
        return self.workflows.get(r["workflow_id"])

    async def _drive(self, run_id: int) -> None:
        lock = self._locks.setdefault(run_id, asyncio.Lock())
        async with lock:
            run = self.conn.execute("select * from run where id=?", (run_id,)).fetchone()
            if run is None or run["status"] in ("cancelled", "blocked_budget"):
                return
            wf = self._wf_for_run(run_id)
            defs = {s.id: s for s in wf.steps}
            rows = {r["step_id"]: r for r in self.conn.execute("select * from step_run where run_id=?", (run_id,))}
            changed = True
            while changed:  # resolve disabled steps whose needs are done
                changed = False
                for sid in topo_order(wf):
                    s = defs[sid]
                    if rows[sid]["status"] == "pending" and not s.enabled and all(
                            rows[n]["status"] in DONE for n in s.needs):
                        self._set_step(run_id, sid, status="skipped", progress=100, finished_at=now_iso())
                        rows[sid] = self.conn.execute("select * from step_run where run_id=? and step_id=?",
                                                      (run_id, sid)).fetchone()
                        changed = True
            for sid in topo_order(wf):
                s = defs[sid]
                if rows[sid]["status"] == "pending" and (run_id, sid) not in self._tasks and all(
                        rows[n]["status"] in DONE for n in s.needs):
                    self._set_step(run_id, sid, status="running", started_at=now_iso())
                    rows[sid] = self.conn.execute("select * from step_run where run_id=? and step_id=?",
                                                  (run_id, sid)).fetchone()
                    task = asyncio.get_running_loop().create_task(self._exec(run_id, run["channel_id"], s, rows))
                    self._tasks[(run_id, sid)] = task
            self._refresh_run(run_id, rows)

    def _refresh_run(self, run_id: int, rows=None) -> None:
        rows = {r["step_id"]: r for r in self.conn.execute("select * from step_run where run_id=?", (run_id,))}
        st = [r["status"] for r in rows.values()]
        prog = sum(r["progress"] for r in rows.values()) / max(1, len(rows))
        running = [sid for sid, r in rows.items() if r["status"] == "running"]
        if "failed" in st and not running:
            status = "failed"
        elif running:
            status = "running"
        elif all(s in DONE for s in st):
            status = "succeeded"
        elif "waiting_approval" in st:
            status = "waiting_approval"
        elif "waiting_limit" in st:
            status = "waiting_limit"
        elif "cancelled" in st:
            status = "cancelled"
        else:
            status = "queued" if "pending" in st else "running"
        cur = self.conn.execute("select status from run where id=?", (run_id,)).fetchone()["status"]
        if cur == "cancelled":
            return
        fields = {"status": status, "progress": round(prog, 2), "current_step": running[0] if running else None}
        if status in ("succeeded", "failed"):
            fields["finished_at"] = now_iso()
            err = next((f"{sid}: {r['error']}" for sid, r in rows.items() if r["status"] == "failed"), None)
            fields["error"] = err
        if status == "running" and not self.conn.execute(
                "select started_at from run where id=?", (run_id,)).fetchone()["started_at"]:
            fields["started_at"] = now_iso()
        self._set_run(run_id, **fields)

    async def _exec(self, run_id: int, channel_id: int | None, s: StepDef, rows) -> None:
        key = (run_id, s.id)
        cancel_ev = asyncio.Event()
        self._cancel[key] = cancel_ev
        slot = self.slots.get(s.slot) if s.slot else None
        idx = None
        try:
            if slot:
                await self._msg(run_id, s.id, f"waiting for {s.slot} slot")
                idx = await slot.acquire()
            inputs = {}
            for n in s.needs:
                r = self.conn.execute("select output_json from step_run where run_id=? and step_id=?",
                                      (run_id, n)).fetchone()
                inputs[n] = json.loads(r["output_json"]) if r and r["output_json"] else {}
            run_params = json.loads(self.conn.execute("select params_json from run where id=?",
                                                      (run_id,)).fetchone()["params_json"])
            auto = run_params.get("_auto", {})
            srow = self.conn.execute("select id from step_run where run_id=? and step_id=?", (run_id, s.id)).fetchone()
            fn = registry()[s.type]
            while True:
                attempts = self.conn.execute("select attempts from step_run where id=?",
                                             (srow["id"],)).fetchone()["attempts"] + 1
                self._set_step(run_id, s.id, attempts=attempts, error=None)
                ctx = StepContext(conn=self.conn, bus=self.bus, run_id=run_id, step_id=s.id, step_run_id=srow["id"],
                                  channel_id=channel_id, params={**s.params, **run_params.get(s.id, {})},
                                  inputs=inputs, config=self.store.resolve(channel_id=channel_id).values,
                                  cancel_event=cancel_ev, on_progress=lambda: self._refresh_run(run_id),
                                  slot_index=idx, auto_reruns=auto.get("counts", {}).get(s.id, 0),
                                  feedback=list(auto.get("notes", {}).get(s.id, {}).values()))
                try:
                    out = await fn(ctx)
                    if self._send_back(run_id, s, out or {}, ctx.config):
                        await ctx.log(f"going back to {out['rerun_from']}: {out.get('rerun_note', '')}")
                        break
                    if out and out.get("rerun_from") and not out.get("rerun_optional"):
                        self._set_step(run_id, s.id, status="failed", finished_at=now_iso(),
                                       error=out.get("rerun_note") or f"{out['rerun_from']} has to run again")
                        break
                    self._set_step(run_id, s.id, status="waiting_approval" if s.gated(ctx.config) else "succeeded",
                                   progress=100, output_json=json.dumps(out or {}),
                                   finished_at=now_iso())
                    break
                except RetryLater as e:
                    self._set_step(run_id, s.id, status="waiting_limit", retry_at=e.retry_at.isoformat(),
                                   message=e.reason, attempts=attempts - 1)
                    self._set_run(run_id, retry_at=e.retry_at.isoformat())
                    break
                except Cancelled:
                    self._set_step(run_id, s.id, status="cancelled", finished_at=now_iso())
                    break
                except Exception as e:  # noqa: BLE001 - any step error is a step failure
                    msg = str(e) or type(e).__name__
                    await ctx.log(f"error (attempt {attempts}): {msg}")
                    if attempts <= s.retries:
                        await asyncio.sleep(self.backoff_base ** attempts if self.backoff_base else 0)
                        continue
                    self._set_step(run_id, s.id, status="failed", error=msg, finished_at=now_iso())
                    break
        except asyncio.CancelledError:
            # Without the event this is a reset, or the engine stopping: "running" makes the next start pick it up again.
            if cancel_ev.is_set():
                self._set_step(run_id, s.id, status="cancelled", finished_at=now_iso())
        finally:
            if slot and idx is not None:
                slot.release(idx)
            self._tasks.pop(key, None)
            self._cancel.pop(key, None)
            cur = self.conn.execute("select status from run where id=?", (run_id,)).fetchone()["status"]
            if cur != "cancelled":
                self._kick(run_id)

    # ---- persistence + events ---------------------------------------------------------------------------
    async def _msg(self, run_id: int, step_id: str, message: str) -> None:
        self._set_step(run_id, step_id, message=message)

    def _set_step(self, run_id: int, step_id: str, **fields) -> None:
        if fields:
            cols = ", ".join(f"{k}=?" for k in fields)
            self.conn.execute(f"update step_run set {cols} where run_id=? and step_id=?",
                              (*fields.values(), run_id, step_id))
        self._emit_step(run_id, step_id)

    def _emit_step(self, run_id: int, step_id: str) -> None:
        r = self.conn.execute("select * from step_run where run_id=? and step_id=?", (run_id, step_id)).fetchone()
        self.bus.publish("step.updated", {k: r[k] for k in (
            "run_id", "step_id", "status", "progress", "message", "error", "attempts", "retry_at",
            "started_at", "finished_at")} | {"step_run_id": r["id"]})

    def _set_run(self, run_id: int, **fields) -> None:
        if fields:
            cols = ", ".join(f"{k}=?" for k in fields)
            self.conn.execute(f"update run set {cols} where id=?", (*fields.values(), run_id))
        self._emit_run(run_id)

    def _emit_run(self, run_id: int) -> None:
        r = self.conn.execute("select * from run where id=?", (run_id,)).fetchone()
        self.bus.publish("run.updated", {k: r[k] for k in (
            "status", "progress", "current_step", "error", "retry_at", "channel_id", "started_at", "finished_at")}
            | {"run_id": r["id"]})


def _descendants(wf: WorkflowDef, step_id: str) -> list[str]:
    out = {step_id}
    changed = True
    while changed:
        changed = False
        for s in wf.steps:
            if s.id not in out and any(n in out for n in s.needs):
                out.add(s.id)
                changed = True
    return [sid for sid in topo_order(wf) if sid in out]
