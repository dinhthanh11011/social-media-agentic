"""Proposals, experiments, and the learn and scout services run by hand."""
import asyncio
import json
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from ..config.store import ConfigError
from ..improve import proposals, upgrade
from ..improve.gitops import GitError
from ..insights import experiments
from ..publish.base import NeedsHuman

HIDDEN = ("payload_json", "source_json")


class VariantIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=30)
    hint: str = Field(min_length=1, max_length=200)


class ExperimentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: int
    dimension: str = Field(pattern=r"^(hook|length|pace|visual_style)$")
    variants: list[VariantIn] = Field(min_length=2, max_length=3)
    min_per_variant: int = Field(3, ge=1, le=20)


def mount_improve_routes(app: FastAPI, state, A) -> None:
    conn = state.conn
    background: set[asyncio.Task] = set()

    def row(pid: int) -> dict:
        r = conn.execute("select * from proposal where id=?", (pid,)).fetchone()
        if not r:
            raise HTTPException(404, "no such proposal")
        d = dict(r)
        src = json.loads(d.get("source_json") or "{}")
        d.update(sources=src.get("sources") or [], worth=src.get("worth"), reason=src.get("reason"), effort=src.get("effort"))
        for k in HIDDEN:
            d.pop(k, None)
        return d

    @app.get("/proposals", dependencies=A)
    async def list_proposals(status: str | None = None, kind: str | None = None, limit: int = 200):
        q, args = "select id from proposal where 1=1", []
        if status:
            q, args = q + " and status=?", [*args, status]
        if kind:
            q, args = q + " and kind=?", [*args, kind]
        rows = conn.execute(q + " order by id desc limit ?", (*args, max(1, min(limit, 500)))).fetchall()
        return [{k: v for k, v in row(r["id"]).items() if k not in ("diff", "test_output")} for r in rows]

    @app.get("/proposals/{pid}", dependencies=A)
    async def get_proposal(pid: int):
        return row(pid)

    @app.post("/proposals/{pid}/apply", dependencies=A)
    async def apply_proposal(pid: int):
        r = row(pid)
        try:
            if r["kind"] == "soft":
                proposals.apply_soft(conn, state.store, pid)
                state.bus.publish("channel.updated", {"id": r["channel_id"]})
            else:
                await upgrade.apply(conn, state.bus, state.extra["repo"], state.extra["home"], pid,
                                    building=state.extra["builder"].lock.locked())
        except (ValueError, upgrade.Busy, upgrade.Dirty, upgrade.NotReady, GitError, ConfigError) as e:
            raise HTTPException(409, str(e)) from None
        state.bus.publish("proposal.updated", {"id": pid, "status": row(pid)["status"], "title": r["title"]})
        return row(pid)

    @app.post("/proposals/{pid}/reject", dependencies=A)
    async def reject_proposal(pid: int):
        row(pid)
        try:
            proposals.reject(conn, pid)
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
        state.bus.publish("proposal.updated", {"id": pid, "status": "rejected"})
        return row(pid)

    @app.post("/proposals/{pid}/revert", dependencies=A)
    async def revert_proposal(pid: int):
        r = row(pid)
        try:
            proposals.revert(conn, state.store, pid)
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
        state.bus.publish("channel.updated", {"id": r["channel_id"]})
        state.bus.publish("proposal.updated", {"id": pid, "status": "reverted"})
        return row(pid)

    @app.post("/proposals/{pid}/build", dependencies=A, status_code=202)
    async def build_proposal(pid: int):
        r, builder = row(pid), state.extra["builder"]
        if r["kind"] not in ("skill", "code") or r["status"] not in ("idea", "pending", "failed"):
            raise HTTPException(409, f"a {r['kind']} proposal that is {r['status']} cannot be built")
        if builder.lock.locked():
            raise HTTPException(409, "another proposal is being built; try again when it is done")
        t = asyncio.get_running_loop().create_task(builder.build(pid))
        background.add(t)
        t.add_done_callback(background.discard)
        return {"id": pid, "status": "building"}

    def experiment(e) -> dict:
        d = dict(e)
        d["variants"] = json.loads(d.pop("variants_json") or "[]")
        d["result"] = json.loads(d.pop("result_json")) if d.get("result_json") else None
        d["counts"] = {v["name"]: conn.execute(
            "select count(*) from run r where json_extract(r.params_json,'$.experiment.id')=? "
            "and json_extract(r.params_json,'$.experiment.variant')=?", (e["id"], v["name"])).fetchone()[0] for v in d["variants"]}
        return d

    @app.get("/experiments", dependencies=A)
    async def list_experiments(channel_id: int | None = None, limit: int = Query(50, ge=1, le=500)):
        q, args = "select * from experiment", ()
        if channel_id is not None:
            q, args = q + " where channel_id=?", (channel_id,)
        return [experiment(e) for e in conn.execute(q + " order by id desc limit ?", (*args, limit))]

    @app.post("/experiments", dependencies=A)
    async def create_experiment(b: ExperimentIn):
        if not conn.execute("select 1 from channel where id=?", (b.channel_id,)).fetchone():
            raise HTTPException(404, "no such channel")
        try:
            eid = experiments.create(conn, b.channel_id, b.dimension, [v.model_dump() for v in b.variants], b.min_per_variant)
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
        state.bus.publish("experiment.created", {"id": eid, "channel_id": b.channel_id})
        return experiment(conn.execute("select * from experiment where id=?", (eid,)).fetchone())

    @app.post("/experiments/{eid}/stop", dependencies=A)
    async def stop_experiment(eid: int):
        if not conn.execute("update experiment set status='stopped', finished_at=? where id=? and status='running'",
                            (datetime.now(timezone.utc).isoformat(), eid)).rowcount:
            raise HTTPException(409, "it is not running")
        return experiment(conn.execute("select * from experiment where id=?", (eid,)).fetchone())

    @app.post("/learn/run", dependencies=A)
    async def learn_now(channel_id: int):
        if not conn.execute("select 1 from channel where id=?", (channel_id,)).fetchone():
            raise HTTPException(404, "no such channel")
        try:
            return await state.extra["learn"].run(channel_id, datetime.now(timezone.utc), force=True)
        except NeedsHuman as e:
            raise HTTPException(409, str(e)) from None

    @app.post("/scout/run", dependencies=A)
    async def scout_now():
        try:
            return {"ideas": await state.extra["scout"].run(datetime.now(timezone.utc))}
        except NeedsHuman as e:
            raise HTTPException(409, str(e)) from None
