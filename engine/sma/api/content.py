"""Review routes: /content (what a run made) and /posts (where and when it goes out)."""
import asyncio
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
        if get(cid)["status"] == "published":
            raise InvalidTransition("this video is already out; edit it on the platform")
        sets = {k: v for k, v in (("caption", b.caption), ("title", b.title)) if v is not None}
        if b.hashtags is not None:
            sets["hashtags_json"] = json.dumps(b.hashtags, ensure_ascii=False)
        if sets:
            conn.execute(f"update content set {', '.join(f'{k}=?' for k in sets)} where id=?", (*sets.values(), cid))
            # Posts not yet out take the new text too.
            d = content_dict(get(cid))
            conn.execute("update post set caption=? where content_id=? and status in ('scheduled','failed','needs_human')",
                         (d["post_text"], cid))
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
        if r["status"] not in ("needs_review", "ready", "draft", "scheduled"):
            raise InvalidTransition(f"this video is {r['status']} and cannot be rejected")
        reason = (b.reason if b else "") or "rejected in review"
        if r["status"] == "scheduled":
            # Its posts are stopped first; one already on its way cannot be called back.
            if conn.execute("select count(*) n from post where content_id=? and status='publishing'", (cid,)).fetchone()["n"]:
                raise InvalidTransition("this video is being posted right now")
            conn.execute("update post set status='cancelled', error=? where content_id=? and status in "
                         "('scheduled','failed','needs_human')", (reason, cid))
        if step := gate_of(r):
            await state.runner.reject(r["run_id"], step, reason)
        elif r["run_id"] and conn.execute("select 1 from run where id=? and status in ('queued','running','waiting_limit','waiting_approval')",
                                          (r["run_id"],)).fetchone():
            await state.runner.cancel(r["run_id"], error=f"rejected in review: {reason}")  # or it would finish it as ready
        conn.execute("update content set status='rejected', review_note=? where id=?", (reason, cid))
        return changed(cid)

    @app.post("/content/{cid}/redo", dependencies=A)
    async def redo(cid: int, b: RedoIn):
        r = get(cid)
        if not r["run_id"]:
            raise InvalidTransition("this video has no run to make it again")
        if r["status"] not in ("needs_review", "ready", "rejected", "draft"):
            raise InvalidTransition(f"this video is {r['status']}; it can no longer be made again")
        # Taken out of the calendar's reach before anything waits, so a tick cannot schedule it meanwhile.
        if not conn.execute("update content set status='draft', review_note=? where id=? and status=?",
                            (b.note, cid, r["status"])).rowcount:
            raise InvalidTransition("this video changed in the meantime; look again")
        try:
            await state.runner.redo(r["run_id"], b.from_, b.note)
        except Exception:
            conn.execute("update content set status=? where id=? and status='draft'", (r["status"], cid))
            raise
        return changed(cid)


class PostPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scheduled_at: datetime


class ResolveIn(BaseModel):
    published: bool  # true: a person posted it (or found it online); false: try again
    url: str = ""


BACKGROUND: set[asyncio.Task] = set()  # held so a running "post now" is not garbage-collected


def mount_post_routes(app: FastAPI, state, A) -> None:
    conn = state.conn
    POST_SELECT = ("select p.*, c.title, c.channel_id, c.videos_json from post p join content c on c.id=p.content_id")

    def get(pid: int) -> dict:
        r = conn.execute(POST_SELECT + " where p.id=?", (pid,)).fetchone()
        if not r:
            raise HTTPException(404, "no such post")
        d = dict(r)
        d["videos"] = json.loads(d.pop("videos_json") or "{}")
        return d

    def changed(pid: int) -> dict:
        d = get(pid)
        state.bus.publish("post.updated", {k: d[k] for k in ("id", "content_id", "status", "scheduled_at", "url", "error")})
        return d

    def utc(t: datetime | None) -> str | None:
        """Times are stored as UTC isoformat (+00:00): a range given with Z or another offset is compared the same way."""
        return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).isoformat() if t else None

    @app.get("/posts", dependencies=A)
    async def posts(status: str | None = None, start: datetime | None = None, end: datetime | None = None):
        q, args = POST_SELECT + " where 1=1", []
        for cond, v in (("p.status=?", status), ("p.scheduled_at>=?", utc(start)), ("p.scheduled_at<?", utc(end))):
            if v:
                q, args = f"{q} and {cond}", [*args, v]
        out = []
        for r in conn.execute(q + " order by p.scheduled_at", args):
            d = dict(r)
            d["videos"] = json.loads(d.pop("videos_json") or "{}")
            out.append(d)
        return out

    @app.patch("/posts/{pid}", dependencies=A)
    async def move(pid: int, b: PostPatch):
        if get(pid)["status"] != "scheduled":
            raise InvalidTransition("only a scheduled post can be moved")
        at = b.scheduled_at if b.scheduled_at.tzinfo else b.scheduled_at.replace(tzinfo=timezone.utc)
        conn.execute("update post set scheduled_at=? where id=? and status='scheduled'",
                     (at.astimezone(timezone.utc).isoformat(), pid))
        return changed(pid)

    @app.post("/posts/{pid}/now", dependencies=A)
    async def now(pid: int):
        if get(pid)["status"] not in ("scheduled", "failed"):
            raise InvalidTransition("this post is not waiting to go out")
        conn.execute("update post set status='scheduled', error=null, scheduled_at=? where id=?",
                     (datetime.now(timezone.utc).isoformat(), pid))
        if svc := state.extra.get("publisher"):
            # The upload can take minutes: it goes on in the background and its progress arrives as post events.
            task = asyncio.create_task(svc.tick(datetime.now(timezone.utc)))
            BACKGROUND.add(task)
            task.add_done_callback(BACKGROUND.discard)
            await asyncio.sleep(0)  # let it claim the post, so the answer shows `publishing`
        return changed(pid)

    @app.post("/posts/{pid}/cancel", dependencies=A)
    async def cancel(pid: int):
        p = get(pid)
        if not conn.execute("update post set status='cancelled', error='cancelled by a person' where id=? and status in "
                            "('scheduled','failed','needs_human')", (pid,)).rowcount:
            raise InvalidTransition(f"this post is {p['status']} and cannot be cancelled")
        if not conn.execute("select count(*) n from post where content_id=? and status not in ('cancelled','published')",
                            (p["content_id"],)).fetchone()["n"]:
            conn.execute("update content set status='rejected', review_note='its post was cancelled' "
                         "where id=? and status='scheduled'", (p["content_id"],))
        return changed(pid)

    @app.post("/posts/{pid}/resolve", dependencies=A)
    async def resolve(pid: int, b: ResolveIn):
        p = get(pid)
        if p["status"] not in ("needs_human", "failed"):
            raise InvalidTransition("this post does not wait for a person")
        if b.published:
            conn.execute("update post set status='published', url=coalesce(nullif(?,''), url), error=null, posted_at=? "
                         "where id=?", (b.url, datetime.now(timezone.utc).isoformat(), pid))
            if not conn.execute("select count(*) n from post where content_id=? and status<>'published'",
                                (p["content_id"],)).fetchone()["n"]:
                conn.execute("update content set status='published' where id=?", (p["content_id"],))
        else:
            conn.execute("update post set status='scheduled', error=null, scheduled_at=? where id=?",
                         (datetime.now(timezone.utc).isoformat(), pid))
        return changed(pid)


def open_command(browser: str, url: str) -> list[str]:
    """The command that opens a sign-in page: in the chosen browser (where the person is signed in), or the default one."""
    return ["/usr/bin/open", *(["-a", browser] if browser else []), url]


def mount_connection_routes(app: FastAPI, state, A) -> None:
    """Sign an account in to its platform. Tokens stay in the Keychain; these routes only say whether one exists."""
    import asyncio as _asyncio

    from .. import secrets
    from ..publish import tiktok, youtube

    conn = state.conn
    HEALTH_MESSAGES = {"needs_scope": "A new permission is needed: sign in again",
                       "login_expired": "The login expired: sign in again"}
    SIGN_IN = {"youtube": lambda: youtube.sign_in, "tiktok": lambda: tiktok.sign_in}

    def account(aid: int):
        r = conn.execute("select a.id, p.key from account a join platform p on p.id=a.platform_id where a.id=?",
                         (aid,)).fetchone()
        if not r:
            raise HTTPException(404, "no such account")
        return r

    async def open_in_browser(url: str) -> None:
        browser = state.store.resolve().values.publishing.sign_in_browser
        p = await _asyncio.create_subprocess_exec(*open_command(browser, url))
        if await p.wait() and browser:  # that browser is not installed: fall back to the default one
            p = await _asyncio.create_subprocess_exec(*open_command("", url))
            await p.wait()

    @app.get("/accounts/{aid}/connection", dependencies=A)
    async def connection(aid: int):
        r = account(aid)
        st = {"platform": r["key"], "supported": r["key"] in SIGN_IN, "connected": bool(secrets.get_account_token(aid))}
        if st["connected"] and (ad := state.extra["publisher"].adapters.get(r["key"])):
            s = await ad.check(aid)
            st |= {"ok": s.ok, "message": s.message}
            # What the platform said while working (a read refused for a missing permission) counts too.
            health = conn.execute("select health from account where id=?", (aid,)).fetchone()["health"]
            if s.ok and health in HEALTH_MESSAGES:
                st |= {"ok": False, "message": HEALTH_MESSAGES[health]}
        return st

    @app.post("/accounts/{aid}/connection", dependencies=A)
    async def connect(aid: int):
        r = account(aid)
        if r["key"] not in SIGN_IN:
            raise HTTPException(422, f"{r['key']} cannot be connected yet; its posts go to a folder")
        try:
            await SIGN_IN[r["key"]]()(aid, open_in_browser)
        except youtube.NeedsHuman as e:
            raise HTTPException(422, str(e)) from None
        except (RuntimeError, TimeoutError) as e:
            raise HTTPException(400, str(e) or "the sign-in took too long") from None
        conn.execute("update account set health='ok' where id=?", (aid,))
        for k in ("metrics", "engage"):  # they may be waiting out a refused read: the new login is used at once
            if svc := state.extra.get(k):
                svc.skip_until.pop(aid, None)
        state.bus.publish("account.updated", {"id": aid})
        return {"ok": True}

    @app.delete("/accounts/{aid}/connection", dependencies=A)
    async def disconnect(aid: int):
        account(aid)
        secrets.delete_account_token(aid)
        state.bus.publish("account.updated", {"id": aid})
        return {"ok": True}
