"""What the Dashboard and Analytics read: followers, views and cost per channel, and each video's numbers by age."""
import json
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, HTTPException

SNAP_COLS = ("views", "likes", "comments", "shares", "watch_time_s", "avg_view_s", "age_hours", "ts")


def mount_insight_routes(app: FastAPI, state, A) -> None:
    conn = state.conn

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
    async def posts(channel_id: int | None = None, limit: int = 200):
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
