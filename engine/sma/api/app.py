"""HTTP + WebSocket API (127.0.0.1 only, bearer token)."""
import asyncio
import hmac
import json
import os
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from .. import __version__, db, paths, repo, secrets
from ..config.schema import json_schema
from ..config.store import ConfigError, ConfigStore
from ..events import EventBus
from ..workflow.defs import WorkflowError, WorkflowRepo
from ..workflow.runner import InvalidTransition, Runner
from ..workflow.steps import registry


@dataclass
class EngineState:
    conn: sqlite3.Connection
    bus: EventBus
    store: ConfigStore
    workflows: WorkflowRepo
    runner: Runner
    terminals: object | None = None
    extra: dict = field(default_factory=dict)

    @classmethod
    def open(cls, home: Path) -> "EngineState":
        secrets.engine_token()  # Studio reads it from the Keychain before its first request
        conn = db.connect(home / "app.db")
        db.migrate(conn)
        bus = EventBus(conn)
        store = ConfigStore(conn)
        workflows = WorkflowRepo(conn)
        workflows.seed_from_dir(paths.workflows_dir(), set(registry()))
        runner = Runner(conn, bus, store, workflows)
        state = cls(conn, bus, store, workflows, runner)
        from ..publish.folder import FolderAdapter
        from ..publish.service import PublishService
        from ..publish.youtube import YouTubeAdapter
        from ..publish.tiktok import TikTokAdapter
        from ..insights.metrics import MetricsService
        from ..publish.quota import QuotaBook
        adapters = {"folder": FolderAdapter(), "youtube": YouTubeAdapter(quota=QuotaBook(conn, store)), "tiktok": TikTokAdapter()}
        state.extra["publisher"] = PublishService(conn, bus, store, adapters)
        from ..publish.producer import ProducerService
        state.extra["producer"] = ProducerService(conn, bus, store, runner)
        state.extra["metrics"] = MetricsService(conn, bus, store, adapters)
        from ..insights.drafter import ClaudeDrafter
        from ..insights.engage import EngageService
        state.extra["engage"] = EngageService(conn, bus, store, adapters, ClaudeDrafter(conn, store))
        from ..notify import MacSender, Notifier, TelegramSender
        state.extra["notifier"] = Notifier(conn, store, [MacSender(), TelegramSender(store)])
        from ..insights.learn import LearnService, learner
        state.extra["learn"] = LearnService(conn, bus, store, learner(conn, store))
        from ..improve.build import Builder, ClaudeEditor, run_tests
        from ..improve.gitops import Repo
        from ..improve.upgrade import UpgradeWatch
        code = Repo(Path(__file__).resolve().parents[3])  # the repo this engine runs from
        state.extra["repo"], state.extra["home"] = code, home
        from .. import budget
        state.extra["builder"] = Builder(conn, bus, code, home, ClaudeEditor(store), run_tests,
                                         allowed=lambda: budget.check(conn, store.resolve().values, None))
        state.extra["upgrade"] = UpgradeWatch(conn, bus, code, home)
        from ..improve.scout import ScoutService, searcher
        state.extra["scout"] = ScoutService(conn, bus, store, searcher(conn, store))
        try:
            from ..agents.terminals import TerminalHub
            state.terminals = TerminalHub(bus)
        except ImportError:
            pass
        return state


class PlatformIn(BaseModel):
    key: str
    name: str


class AccountIn(BaseModel):
    platform_id: int
    handle: str
    display_name: str = ""


class ChannelIn(BaseModel):
    account_id: int
    name: str
    topic: str = ""
    persona: dict = {}
    brand: dict = {}


class ConfigPut(BaseModel):
    scope: str
    scope_id: int | None = None
    key: str
    value: object = None


class ConfigDel(BaseModel):
    scope: str
    scope_id: int | None = None
    key: str


class WorkflowPut(BaseModel):
    yaml: str


class RunIn(BaseModel):
    workflow: str
    channel_id: int | None = None
    params: dict = {}


class ProgressIn(BaseModel):
    pct: float
    message: str = ""


class RejectIn(BaseModel):
    reason: str = ""


class SecretIn(BaseModel):
    value: str


def _row(r) -> dict:
    return {k: r[k] for k in r.keys()}


def _token_ok(given: str | None) -> bool:
    return bool(given) and hmac.compare_digest(given, secrets.engine_token())


def create_app(state: EngineState) -> FastAPI:
    app = FastAPI(title="Social Media Agentic engine", version=__version__)
    conn = state.conn

    async def auth(request: Request):
        h = request.headers.get("authorization", "")
        if not _token_ok(h.removeprefix("Bearer ").strip() if h.startswith("Bearer ") else None):
            raise HTTPException(401, "invalid token")

    A = [Depends(auth)]

    @app.exception_handler(ConfigError)
    async def _cfg_err(_, e: ConfigError):
        return JSONResponse({"key": e.key, "message": e.message}, status_code=422)

    @app.exception_handler(WorkflowError)
    async def _wf_err(_, e: WorkflowError):
        return JSONResponse({"message": str(e)}, status_code=422)

    @app.exception_handler(InvalidTransition)
    async def _transition(_, e: InvalidTransition):
        return JSONResponse({"message": str(e)}, status_code=409)

    @app.get("/health")
    async def health():
        last = conn.execute("select coalesce(max(id),0) i from event_log").fetchone()["i"]
        return {"ok": True, "version": __version__, "pid": os.getpid(), "last_event_id": last}

    # ---- entities ----
    @app.get("/platforms", dependencies=A)
    async def platforms():
        return [p.__dict__ for p in repo.list_platforms(conn)]

    @app.post("/platforms", dependencies=A)
    async def add_platform(b: PlatformIn):
        return repo.ensure_platform(conn, b.key, b.name).__dict__

    @app.get("/accounts", dependencies=A)
    async def accounts():
        return [a.__dict__ for a in repo.list_accounts(conn)]

    @app.post("/accounts", dependencies=A)
    async def add_account(b: AccountIn):
        return repo.create_account(conn, b.platform_id, b.handle, b.display_name).__dict__

    @app.get("/channels", dependencies=A)
    async def channels():
        return [c.__dict__ for c in repo.list_channels(conn)]

    @app.post("/channels", dependencies=A)
    async def add_channel(b: ChannelIn):
        c = repo.create_channel(conn, b.account_id, b.name, b.topic, b.persona, b.brand)
        state.bus.publish("channel.updated", {"id": c.id})
        return c.__dict__

    @app.get("/channels/{cid}", dependencies=A)
    async def get_channel(cid: int):
        c = repo.get_channel(conn, cid)
        if not c:
            raise HTTPException(404, "no such channel")
        return c.__dict__

    @app.patch("/channels/{cid}", dependencies=A)
    async def patch_channel(cid: int, body: dict):
        if not repo.get_channel(conn, cid):
            raise HTTPException(404, "no such channel")
        try:
            c = repo.update_channel(conn, cid, **body)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        state.bus.publish("channel.updated", {"id": cid})
        return c.__dict__

    # ---- config ----
    @app.get("/config/schema", dependencies=A)
    async def config_schema():
        return json_schema()

    @app.get("/config", dependencies=A)
    async def get_config(scope: str = "global", scope_id: int | None = None):
        kw = {"channel": "channel_id", "account": "account_id", "platform": "platform_id"}.get(scope)
        r = state.store.resolve(**({kw: scope_id} if kw else {}))
        return {"layer": state.store.layer(scope, scope_id), "effective": r.values.model_dump(), "source": r.source}

    @app.put("/config", dependencies=A)
    async def put_config(b: ConfigPut):
        state.store.set(b.scope, b.scope_id, b.key, b.value)
        state.bus.publish("config.updated", {"scope": b.scope, "scope_id": b.scope_id, "key": b.key})
        return {"ok": True}

    @app.delete("/config", dependencies=A)
    async def del_config(b: ConfigDel):
        state.store.unset(b.scope, b.scope_id, b.key)
        state.bus.publish("config.updated", {"scope": b.scope, "scope_id": b.scope_id, "key": b.key})
        return {"ok": True}

    # ---- workflows ----
    @app.get("/workflows", dependencies=A)
    async def workflows():
        return state.workflows.list()

    @app.get("/workflows/{name}", dependencies=A)
    async def workflow(name: str):
        row_id, version, text = state.workflows.current_yaml(name)
        return {"id": row_id, "version": version, "yaml": text,
                "def": state.workflows.get(row_id).model_dump(), "step_types": sorted(registry())}

    @app.put("/workflows/{name}", dependencies=A)
    async def put_workflow(name: str, b: WorkflowPut):
        from ..workflow.defs import parse_yaml
        if parse_yaml(b.yaml, set(registry())).name != name:
            raise WorkflowError("workflow name in YAML must match the URL")
        row_id, version = state.workflows.save(b.yaml, set(registry()))
        state.bus.publish("workflow.updated", {"name": name, "version": version})
        return {"id": row_id, "version": version}

    # ---- runs ----
    @app.get("/runs", dependencies=A)
    async def runs(channel_id: int | None = None, status: str | None = None, limit: int = 100):
        q = ("select r.*, w.name workflow_name, w.version workflow_version from run r "
             "join workflow w on w.id=r.workflow_id where 1=1")
        args: list = []
        if channel_id is not None:
            q += " and r.channel_id=?"
            args.append(channel_id)
        if status:
            q += " and r.status=?"
            args.append(status)
        q += " order by r.id desc limit ?"
        args.append(limit)
        return [_row(r) for r in conn.execute(q, args)]

    @app.get("/runs/{rid}", dependencies=A)
    async def run(rid: int):
        r = conn.execute("select r.*, w.name workflow_name, w.version workflow_version from run r "
                         "join workflow w on w.id=r.workflow_id where r.id=?", (rid,)).fetchone()
        if not r:
            raise HTTPException(404, "no such run")
        wf = state.workflows.get(r["workflow_id"])
        order = {s.id: i for i, s in enumerate(wf.steps)}
        defs = {s.id: s for s in wf.steps}
        cfg = state.store.resolve(channel_id=r["channel_id"]).values
        steps = sorted((_row(s) for s in conn.execute("select * from step_run where run_id=?", (rid,))),
                       key=lambda s: order.get(s["step_id"], 999))
        for s in steps:
            d = defs.get(s["step_id"])
            s["needs"], s["gate"], s["enabled"] = (d.needs, d.gated(cfg), d.enabled) if d else ([], False, True)
        cost = conn.execute("select coalesce(sum(usd),0) s from cost_entry where run_id=?", (rid,)).fetchone()["s"]
        arts = [_row(a) for a in conn.execute("select * from artifact where run_id=? order by id", (rid,))]
        terms = {}
        for e in conn.execute("select payload_json from event_log where type='step.terminal' "
                              "and json_extract(payload_json,'$.run_id')=? order by id", (rid,)):
            p = json.loads(e["payload_json"])
            if state.terminals is not None and state.terminals.get(p["terminal_id"]):
                terms[p["step_id"]] = p["terminal_id"]
        return {"run": _row(r) | {"cost_usd": cost}, "steps": steps, "artifacts": arts, "terminals": terms}

    @app.post("/runs", dependencies=A)
    async def start_run(b: RunIn):
        rid = await state.runner.start(b.workflow, b.channel_id, b.params)
        return {"id": rid}

    @app.post("/runs/{rid}/cancel", dependencies=A)
    async def cancel_run(rid: int):
        await state.runner.cancel(rid)
        return {"ok": True}

    @app.post("/runs/{rid}/steps/{step}/approve", dependencies=A)
    async def approve(rid: int, step: str):
        await state.runner.approve(rid, step)
        return {"ok": True}

    @app.post("/runs/{rid}/steps/{step}/reject", dependencies=A)
    async def reject(rid: int, step: str, b: RejectIn | None = None):
        await state.runner.reject(rid, step, b.reason if b else "")
        return {"ok": True}

    @app.post("/runs/{rid}/steps/{step}/rerun", dependencies=A)
    async def rerun(rid: int, step: str):
        await state.runner.rerun_from(rid, step)
        return {"ok": True}

    @app.post("/runs/{rid}/steps/{step}/progress", dependencies=A)
    async def progress(rid: int, step: str, b: ProgressIn):
        r = conn.execute("select id from step_run where run_id=? and step_id=?", (rid, step)).fetchone()
        if not r:
            raise HTTPException(404, "no such step")
        pct = max(0.0, min(100.0, b.pct))
        conn.execute("update step_run set progress=?, message=? where id=?", (pct, b.message, r["id"]))
        state.bus.publish("step.updated", {"run_id": rid, "step_id": step, "step_run_id": r["id"],
                                           "progress": pct, "message": b.message})
        state.runner._refresh_run(rid)
        return {"ok": True}

    @app.get("/runs/{rid}/steps/{step}/logs", dependencies=A)
    async def logs(rid: int, step: str, after: int = 0):
        return [_row(r) for r in conn.execute(
            "select l.id, l.ts, l.line from step_log l join step_run s on s.id=l.step_run_id "
            "where s.run_id=? and s.step_id=? and l.id>? order by l.id", (rid, step, after))]

    @app.get("/artifacts/{aid}", dependencies=A)
    async def artifact(aid: int):
        r = conn.execute("select path from artifact where id=?", (aid,)).fetchone()
        if not r or not Path(r["path"]).is_file():
            raise HTTPException(404, "no such artifact")
        return FileResponse(r["path"])

    # ---- secrets ----
    @app.get("/secrets", dependencies=A)
    async def get_secrets():
        return {n: secrets.has_secret(n) for n in secrets.ALLOWED}

    @app.put("/secrets/{name}", dependencies=A)
    async def put_secret(name: str, b: SecretIn):
        try:
            secrets.set_secret(name, b.value)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None
        return {"ok": True}

    # ---- events ----
    @app.websocket("/events")
    async def events(ws: WebSocket, since_id: int = 0, token: str | None = None):
        if not _token_ok(token):
            await ws.close(code=4401)
            return
        await ws.accept()

        async def send():
            # Tells the client it is connected, even when nothing happens for a while.
            await ws.send_text(json.dumps({"id": 0, "ts": "", "type": "hello", "payload": {}}))
            async for ev in state.bus.subscribe(since_id):
                await ws.send_text(json.dumps(ev.to_dict(), default=str))

        sender = asyncio.create_task(send())
        try:
            while True:  # receiving is the only way to notice that an idle client left
                await ws.receive_text()
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            sender.cancel()
            await asyncio.gather(sender, return_exceptions=True)

    from .content import mount_connection_routes, mount_content_routes, mount_post_routes
    mount_content_routes(app, state, A)
    mount_post_routes(app, state, A)
    mount_connection_routes(app, state, A)
    from .insights import mount_insight_routes
    mount_insight_routes(app, state, A)
    from .improve import mount_improve_routes
    mount_improve_routes(app, state, A)

    @app.post("/notifications/test", dependencies=A)
    async def notification_test():
        return {"sent_to": await state.extra["notifier"].test()}

    if state.terminals is not None:
        from ..agents.terminals import mount_terminal_routes
        mount_terminal_routes(app, state, A, _token_ok)

    return app
