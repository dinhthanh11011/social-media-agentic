"""The last look before a person sees it: measure the files, let an editor agent watch, send back or write the post."""
import asyncio
import json

from ..agents.json_agent import run_json
from ..video import qc as check
from ..workflow.errors import StepFailed
from ..workflow.steps import StepContext, step_type
from .common import channel_vars, project
from .research import facts_text
from .writing import script_text


@step_type("qc")
async def qc(ctx: StepContext) -> dict:
    p, v = project(ctx), ctx.config.video
    shapes = list((ctx.inputs.get("render") or {}).get("videos") or v.formats)  # every file the render made
    bad = [x for f in await asyncio.gather(*(check.technical(p.video(fmt), fmt, ctx.config) for fmt in shapes)) for x in f]
    if bad:  # a new script does not mend a broken file: this needs a person or a retry of the render
        raise StepFailed("; ".join(bad))
    await ctx.progress(30, "files are fine; watching the video")
    fmt = v.formats[0]
    await check.review_sheet(p.video(fmt), [x["dur"] for x in p.read_json(p.vo)], p.strip(fmt))
    await ctx.artifact(p.strip(fmt), "image", "contact sheet")
    script, n = ctx.inputs["script"], len(ctx.inputs["script"]["scenes"])

    def problems(d: dict) -> list[str]:
        out = [f"there is no scene {i['scene']}" for i in d["issues"] if i["scene"] >= n]
        if d["score"] < v.qc_min_score and not d["issues"]:
            out.append("a low score needs at least one issue with a fix")
        return out
    r = await run_json(ctx, "qc_review", {
        "strip": p.strip(fmt), "script": script_text(script), "facts": facts_text(ctx.inputs["research_facts"]),
        "storyboard": json.dumps(p.read_json(p.scenes), ensure_ascii=False)}, schema="qc", tools=["Read"], check=problems)
    for i in r["issues"]:
        await ctx.log(f"scene {i['scene']}: {i['problem']} -> {i['fix']}")
    await ctx.log(f"score {r['score']:g} of 10, at least {v.qc_min_score} wanted")
    out = {"score": r["score"], "issues": r["issues"], "passed": r["score"] >= v.qc_min_score}
    if not out["passed"] and ctx.auto_reruns < v.qc_max_loops:
        out |= {"rerun_from": r["fix_from"] or "storyboard", "rerun_optional": True, "rerun_note": "\n".join(
            f"scene {i['scene']}: {i['problem']} Fix: {i['fix']}" for i in r["issues"])}
    return out


def clean_hashtags(tags: list[str]) -> list[str]:
    """One `#word` per tag: no spaces or invisible characters (a soft hyphen breaks a tag on every platform), no repeats."""
    import unicodedata
    out, seen = [], set()
    for t in tags:
        w = "".join(c for c in t if not c.isspace() and unicodedata.category(c) not in ("Cf", "Cc")).lstrip("#")
        if w and w.lower() not in seen:
            seen.add(w.lower())
            out.append(f"#{w}")
    return out


@step_type("caption_post")
async def caption_post(ctx: StepContext) -> dict:
    """The text of the post, and the `content` row that publishing starts from."""
    script, topic = ctx.inputs["script"], ctx.inputs["topic_pick"]
    r = await run_json(ctx, "caption_post", {**channel_vars(ctx), "script": script_text(script)}, schema="caption")
    r["hashtags"] = clean_hashtags(r["hashtags"])
    credits = [*([m] if (m := ctx.inputs.get("music", {}).get("credit")) else []),
               *(f"Photo: {c}" for c in ctx.inputs.get("visuals", {}).get("credits", []))]
    out = {**r, "credits": credits, "youtube_description": "\n\n".join(
        [r["youtube_description"], *(["\n".join(credits)] if credits else [])])}
    q = ctx.inputs.get("qc", {})
    passed = q.get("passed", True)
    render = ctx.inputs["render"]
    # Credits stay apart from the caption so that editing the caption in review can never drop one.
    row = {"topic": topic["topic"], "title": script["title"], "script_json": json.dumps(script, ensure_ascii=False),
           "video_path": render["mp4"], "caption": r["caption"], "credits_json": json.dumps(credits, ensure_ascii=False),
           "videos_json": json.dumps(render.get("videos") or {"9x16": render["mp4"]}),
           "youtube_description": out["youtube_description"], "youtube_title": r["youtube_title"], "qc_score": q.get("score"),
           "qc_issues_json": json.dumps(q.get("issues", []), ensure_ascii=False),
           "hashtags_json": json.dumps(r["hashtags"], ensure_ascii=False), "ai_label": 1,
           # A person approves this step in review mode; the runner then makes it "ready".
           "status": "ready" if passed and ctx.config.autonomy.publish_mode != "review" else "needs_review"}
    have = ctx.conn.execute("select id from content where run_id=?", (ctx.run_id,)).fetchone()
    if have:
        cid = have["id"]
        ctx.conn.execute(f"update content set {', '.join(f'{k}=?' for k in row)} where id=?", (*row.values(), cid))
    else:
        cid = ctx.conn.execute(f"insert into content(channel_id, run_id, {', '.join(row)}) values (?,?,{','.join('?' * len(row))})",
                               (ctx.channel_id, ctx.run_id, *row.values())).lastrowid
    return {**out, "content_id": cid}
