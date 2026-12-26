"""What the Dashboard and Analytics read: followers, views and cost per channel, and each video's numbers by age."""
import json
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from ..insights.engage import OWN, problems
from ..workflow.runner import InvalidTransition

SNAP_COLS = ("views", "likes", "comments", "shares", "watch_time_s", "avg_view_s", "age_hours", "ts")


class ReplyPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply_text: str = Field(max_length=300)


def mount_insight_routes(app: FastAPI, state, A) -> None:
    conn = state.conn

    def comment(cid: int) -> dict:
        r = conn.execute("select c.*, ct.title video_title from comment c left join post p on p.id=c.post_id "
                         "left join content ct on ct.id=p.content_id where c.id=?", (cid,)).fetchone()
        if not r:
            raise HTTPException(404, "no such comment")
        return dict(r)

    def banned_of(account_id: int) -> list[str]:
        r = conn.execute("select persona_json from channel where account_id=? or exists (select 1 from json_each(also_post_to_json) "
                         "where value=?) limit 1", (account_id, account_id)).fetchone()
        p = json.loads(r["persona_json"] or "{}") if r else {}
        b = p.get("banned_words") or p.get("banned") or []
        return [w.strip() for w in (b.split(",") if isinstance(b, str) else b) if w.strip()]

    def changed(cid: int) -> dict:
        d = comment(cid)
        state.bus.publish("comment.updated", {"id": cid, "status": d["status"]})
        return d

    @app.get("/comments", dependencies=A)
    async def comments(status: str | None = None, account_id: int | None = None, limit: int = Query(200, ge=1, le=1000)):
        q, args = ("select c.*, ct.title video_title from comment c left join post p on p.id=c.post_id "
                   "left join content ct on ct.id=p.content_id where 1=1"), []
        for cond, v in (("c.status=?", status), ("c.account_id=?", account_id)):
            if v is not None:
                q, args = f"{q} and {cond}", [*args, v]
        return [dict(r) for r in conn.execute(q + " order by c.published_at desc, c.id desc limit ?", (*args, limit))]

    @app.get("/comments/{cid}", dependencies=A)
    async def one_comment(cid: int):
        return comment(cid)

    def not_own(c: dict) -> None:
        if c.get("error") == OWN:
            raise InvalidTransition("one of your own accounts wrote this comment: the app never answers its own accounts")

    @app.patch("/comments/{cid}", dependencies=A)
    async def edit_reply(cid: int, b: ReplyPatch):
        c = comment(cid)
        not_own(c)
        if c["status"] not in ("new", "drafted", "failed", "skipped"):
            raise InvalidTransition(f"this reply is {c['status']}")
        if why := problems(b.reply_text, banned_of(c["account_id"]), c["text"]):
            raise HTTPException(422, why)
        conn.execute("update comment set reply_text=?, status=case when status='new' then 'drafted' else status end where id=?",
                     (b.reply_text.strip(), cid))
        return changed(cid)

    @app.post("/comments/{cid}/send", dependencies=A)
    async def send_reply(cid: int):
        c = comment(cid)
        not_own(c)
        if c["status"] not in ("drafted", "failed", "skipped"):
            raise InvalidTransition(f"this reply is {c['status']} and cannot be sent")
        if why := problems(c["reply_text"] or "", banned_of(c["account_id"]), c["text"]):
            raise HTTPException(422, why)
        conn.execute("update comment set status='approved', error=null, send_after=? where id=?",
                     (datetime.now(timezone.utc).isoformat(), cid))
        return changed(cid)

    @app.post("/comments/{cid}/skip", dependencies=A)
    async def skip_reply(cid: int):
        if not conn.execute("update comment set status='skipped', error='skipped by a person' where id=? and status in "
                            "('new','drafted','failed','unknown')", (cid,)).rowcount:
            raise InvalidTransition(f"this reply is {comment(cid)['status']} and cannot be skipped")
        return changed(cid)

    def accounts_of(ch) -> list[int]:
        return [ch["account_id"], *json.loads(ch["also_post_to_json"] or "[]")]

    def followers(account_id: int, now: datetime) -> tuple[int | None, int | None]:
        """The newest follower count, and the change since the count of a week ago (or the oldest one, if younger)."""
        q = "select followers from metric_snapshot where post_id is null and account_id=? and followers is not null"
        new = conn.execute(q + " order by ts desc limit 1", (account_id,)).fetchone()
        if not new:
            return None, None
        old = conn.execute(q + " and ts<=? order by ts desc limit 1", (account_id, (now - timedelta(days=7)).isoformat())).fetchone() \
            or conn.execute(q + " order by ts limit 1", (account_id,)).fetchone()
        return new["followers"], new["followers"] - old["followers"]

    @app.get("/metrics/summary", dependencies=A)
    async def summary():
        now = datetime.now(timezone.utc)
        month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
        out = []
        for ch in conn.execute("select id, name, account_id, also_post_to_json from channel order by id").fetchall():
            figs = [followers(a, now) for a in accounts_of(ch)]
            known = [f for f in figs if f[0] is not None]
            views = conn.execute(
                "select coalesce(sum(m.views),0) v from post p join content c on c.id=p.content_id "
                "join metric_snapshot m on m.id=(select id from metric_snapshot where post_id=p.id order by ts desc, id desc limit 1) "
                "where c.channel_id=? and p.posted_at>=?", (ch["id"], month)).fetchone()["v"]
            out.append({
                "channel_id": ch["id"], "name": ch["name"],
                "followers": sum(f[0] for f in known) if known else None,
                "followers_change_7d": sum(f[1] for f in known) if known else None,
                "views_month": views,
                "videos_running": conn.execute("select count(*) n from run where channel_id=? and status in "
                                               "('queued','running','waiting_limit','waiting_approval')", (ch["id"],)).fetchone()["n"],
                "cost_month_usd": round(conn.execute("select coalesce(sum(usd),0) s from cost_entry where channel_id=? and ts>=?",
                                                     (ch["id"], month.replace("T", " ")[:19])).fetchone()["s"], 4)})
        return out

    @app.get("/metrics/posts", dependencies=A)
    async def posts(channel_id: int | None = None, limit: int = Query(200, ge=1, le=1000)):
        q = ("select p.id post_id, p.content_id, c.title, c.channel_id, pl.key platform, a.handle, p.url, p.posted_at "
             "from post p join content c on c.id=p.content_id join account a on a.id=p.account_id "
             "join platform pl on pl.id=a.platform_id where p.status='published'")
        rows = conn.execute(q + (" and c.channel_id=?" if channel_id else "") + " order by p.posted_at desc limit ?",
                            (channel_id, limit) if channel_id else (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["snapshots"] = {m["milestone"]: {k: m[k] for k in SNAP_COLS} for m in conn.execute(
                f"select milestone, {', '.join(SNAP_COLS)} from metric_snapshot where post_id=? order by ts", (r["post_id"],))}
            out.append(d)
        return out

    @app.get("/metrics/accounts/{aid}/series", dependencies=A)
    async def series(aid: int, days: int = 30):
        if not conn.execute("select 1 from account where id=?", (aid,)).fetchone():
            raise HTTPException(404, "no such account")
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        return [dict(r) for r in conn.execute(
            "select ts, followers, views from metric_snapshot where post_id is null and account_id=? and ts>=? order by ts",
            (aid, since))]
