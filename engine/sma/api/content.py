"""Review routes: /content (what a run made) and /posts (where and when it goes out)."""
import json
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from ..publish.calendar import schedule_ready
from ..workflow.runner import InvalidTransition

class ContentPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")  # credits come from the licences and cannot be edited
    caption: str | None = None
    hashtags: list[str] | None = None
    title: str | None = None


class RedoIn(BaseModel):
    from_: Literal["script", "storyboard"] = Field(alias="from")
    note: str = ""


class ReasonIn(BaseModel):
    reason: str = ""


def post_text(caption: str, credits: list[str]) -> str:
    """What goes out under the video: the caption a person may edit, then the credits the licences ask for."""
    return "\n".join([caption.rstrip(), *credits]) if credits else caption.rstrip()


def content_dict(r) -> dict:
    d = {k: r[k] for k in r.keys()}
    for k, default in (("hashtags_json", []), ("credits_json", []), ("qc_issues_json", []), ("videos_json", {}),
                       ("script_json", None)):
        d[k.removesuffix("_json")] = json.loads(d.pop(k) or "null") if d.get(k) else default
    d["caption"] = d.get("caption") or ""
    d["post_text"] = post_text(d["caption"], d["credits"])
    return d


def mount_content_routes(app: FastAPI, state, A) -> None:
    conn = state.conn

    def get(cid: int):
        r = conn.execute("select * from content where id=?", (cid,)).fetchone()
        if not r:
            raise HTTPException(404, "no such content")
        return r

    def changed(cid: int) -> dict:
        d = content_dict(get(cid))
        state.bus.publish("content.updated", {"id": cid, "status": d["status"], "channel_id": d["channel_id"]})
        return d

    def gate_of(r) -> str | None:
        """The run's step that waits for this review, if any."""
        if not r["run_id"]:
            return None
        g = conn.execute("select step_id from step_run where run_id=? and status='waiting_approval' order by id desc",
                         (r["run_id"],)).fetchone()
        return g["step_id"] if g else None

    @app.get("/content", dependencies=A)
    async def list_content(status: str | None = None, channel_id: int | None = None, limit: int = 100):
        q, args = "select * from content where 1=1", []
        if status:
            q, args = q + " and status=?", [*args, status]
        if channel_id:
            q, args = q + " and channel_id=?", [*args, channel_id]
        rows = conn.execute(q + " order by id desc limit ?", (*args, limit)).fetchall()
        return [content_dict(r) for r in rows]

    @app.get("/content/{cid}", dependencies=A)
    async def one(cid: int):
        d = content_dict(get(cid))
        d["posts"] = [dict(p) for p in conn.execute("select * from post where content_id=? order by id", (cid,))]
        return d

    @app.patch("/content/{cid}", dependencies=A)
    async def patch(cid: int, b: ContentPatch):
        get(cid)
        sets = {k: v for k, v in (("caption", b.caption), ("title", b.title)) if v is not None}
        if b.hashtags is not None:
            sets["hashtags_json"] = json.dumps(b.hashtags, ensure_ascii=False)
        if sets:
            conn.execute(f"update content set {', '.join(f'{k}=?' for k in sets)} where id=?", (*sets.values(), cid))
            # Posts not yet out take the new text too.
            d = content_dict(get(cid))
            conn.execute("update post set caption=? where content_id=? and status='scheduled'", (d["post_text"], cid))
        return changed(cid)

    @app.post("/content/{cid}/approve", dependencies=A)
    async def approve(cid: int):
        r = get(cid)
        if r["status"] != "needs_review":
            raise InvalidTransition(f"this video is {r['status']}, not waiting for review")
        if step := gate_of(r):
            await state.runner.approve(r["run_id"], step)
        conn.execute("update content set status='ready' where id=? and status='needs_review'", (cid,))
        schedule_ready(conn, state.store, datetime.now(timezone.utc))
        return changed(cid)

    @app.post("/content/{cid}/reject", dependencies=A)
    async def reject(cid: int, b: ReasonIn | None = None):
        r = get(cid)
        if r["status"] not in ("needs_review", "ready", "draft"):
            raise InvalidTransition(f"this video is {r['status']} and cannot be rejected")
        reason = (b.reason if b else "") or "rejected in review"
        if step := gate_of(r):
            await state.runner.reject(r["run_id"], step, reason)
        conn.execute("update content set status='rejected', review_note=? where id=?", (reason, cid))
        return changed(cid)

    @app.post("/content/{cid}/redo", dependencies=A)
    async def redo(cid: int, b: RedoIn):
        r = get(cid)
        if not r["run_id"]:
            raise InvalidTransition("this video has no run to make it again")
        if r["status"] not in ("needs_review", "ready", "rejected", "draft"):
            raise InvalidTransition(f"this video is {r['status']}; it can no longer be made again")
        await state.runner.redo(r["run_id"], b.from_, b.note)
        conn.execute("update content set status='draft', review_note=? where id=?", (b.note, cid))
        return changed(cid)
