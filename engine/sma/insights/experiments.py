"""A/B experiments: each new video of a channel takes the next variant in turn; the 72 h numbers decide."""
import json
from datetime import datetime, timedelta, timezone

LIFT = 0.20  # the best variant must beat the next by this much to be called the winner
EXPIRES = timedelta(days=30)

_TAGGED = "json_extract(r.params_json, '$.experiment.id')=? and json_extract(r.params_json, '$.experiment.variant')=?"


def running(conn, channel_id: int):
    return conn.execute("select * from experiment where channel_id=? and status='running' order by id desc limit 1",
                        (channel_id,)).fetchone()


def create(conn, channel_id: int, dimension: str, variants: list[dict], min_per_variant: int = 3) -> int:
    if len(variants) < 2 or len({v["name"] for v in variants}) != len(variants):
        raise ValueError("an experiment needs at least two variants with different names")
    if running(conn, channel_id):
        raise ValueError("this channel already has an experiment running")
    vs = [{"name": str(v["name"]), "hint": str(v["hint"])} for v in variants]
    return conn.execute("insert into experiment(channel_id, name, dimension, variants_json, min_per_variant) values (?,?,?,?,?)",
                        (channel_id, f"{dimension}: " + " vs ".join(v["name"] for v in vs), dimension, json.dumps(vs),
                         max(1, int(min_per_variant)))).lastrowid


def assign(conn, channel_id: int) -> dict | None:
    """The variant with the fewest runs so far (ties: list order), as the tag a run carries in its params."""
    e = running(conn, channel_id)
    if e is None:
        return None
    def runs(name: str) -> int:
        return conn.execute(f"select count(*) from run r where {_TAGGED}", (e["id"], name)).fetchone()[0]
    v = min(json.loads(e["variants_json"]), key=lambda v: runs(v["name"]))  # min keeps the first of equals
    return {"id": e["id"], "variant": v["name"], "dimension": e["dimension"], "hint": v["hint"]}


def _created(e) -> datetime:
    return datetime.fromisoformat(e["created_at"]).replace(tzinfo=timezone.utc)


def evaluate(conn, exp_id: int, now: datetime) -> dict | None:
    """Judge on the posts that have a 72 h reading; None while some variant has too few. Old experiments expire."""
    e = conn.execute("select * from experiment where id=?", (exp_id,)).fetchone()
    if e is None or e["status"] != "running":
        return None
    views, watch = {}, {}
    for v in json.loads(e["variants_json"]):
        rows = conn.execute(f"select m.views, m.avg_view_s from content c join run r on r.id=c.run_id "
                            f"join post p on p.content_id=c.id join metric_snapshot m on m.post_id=p.id and m.milestone='72h' "
                            f"where {_TAGGED} and m.views is not null", (exp_id, v["name"])).fetchall()
        if len(rows) < e["min_per_variant"]:
            if now - _created(e) > EXPIRES:
                conn.execute("update experiment set status='expired', finished_at=? where id=?", (now.isoformat(), exp_id))
            return None
        views[v["name"]] = sum(r["views"] for r in rows) / len(rows)
        w = [r["avg_view_s"] for r in rows if r["avg_view_s"] is not None]
        watch[v["name"]] = sum(w) / len(w) if w else None
    order = sorted(views, key=views.get, reverse=True)
    best, nxt = views[order[0]], views[order[1]]
    lift = (best / nxt - 1) if nxt else (1.0 if best else 0.0)
    result = {"views": views, "avg_view_s": watch, "winner": order[0] if lift >= LIFT else None, "lift": round(lift, 3)}
    conn.execute("update experiment set status='finished', result_json=?, finished_at=? where id=?",
                 (json.dumps(result), now.isoformat(), exp_id))
    return result
