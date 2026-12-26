"""The words and the pictures plan: script (draft, then an editor pass) -> storyboard."""
import json
import re

import jsonschema

from .. import paths
from ..agents.json_agent import run_json
from ..config.schema import AppConfig
from ..video.captions import Chunks, split_words
from ..workflow.steps import StepContext, step_type
from .common import banned_words, channel, channel_vars, feedback_block, project
from .research import facts_text

SYMBOLS = re.compile(r"[\d%$€£°&@#*/\\\[\]{}()<>=+_]")
MARGIN = 0.05  # keep the estimate this far inside the allowed length: a real voice varies


def word_range(cfg: AppConfig) -> tuple[int, int]:
    wps = cfg.content.words_per_second[cfg.content.language]
    return round(cfg.video.min_seconds * wps * (1 + MARGIN)), round(cfg.video.max_seconds * wps * (1 - MARGIN))


def spoken_words(script: dict) -> int:
    return sum(len(split_words(line["say"])) for s in script["scenes"] for line in s["lines"])


def script_problems(script: dict, cfg: AppConfig, banned: list[str]) -> list[str]:
    lo, hi = word_range(cfg)
    n, wps = spoken_words(script), cfg.content.words_per_second[cfg.content.language]
    out = []
    if not lo <= n <= hi:
        out.append(f"it has {n} spoken words, about {n / wps:.0f} seconds; it must have {lo} to {hi}")
    longest = 10 if cfg.content.language == "vi" else 9
    for i, scene in enumerate(script["scenes"]):
        for j, line in enumerate(scene["lines"]):
            say, where = line["say"], f"scene {i} line {j} (\"{line['say'][:40]}\")"
            if m := SYMBOLS.search(say):
                out.append(f"{where}: `say` contains \"{m.group()}\"; write it as spoken words and put the short form in `show`")
            if not split_words(say):
                out.append(f"{where}: nothing to say")
            elif len(split_words(say)) > longest:
                out.append(f"{where}: {len(split_words(say))} words do not fit in one caption; split it")
            for w in banned:
                if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", f"{say} {line.get('show', '')}", re.I):
                    out.append(f"{where}: the channel never says \"{w}\"")
    beats = [s["beat"] for s in script["scenes"]]
    if beats[0] != "hook" or beats[-1] != "close":
        out.append("the first scene must be the hook and the last one the close")
    first = sum(len(split_words(x["say"])) for x in script["scenes"][0]["lines"])
    if first > (20 if cfg.content.language == "vi" else 16):
        out.append(f"the hook scene has {first} words; say it in 12 or fewer")
    return out[:15]


def to_chunks(script: dict) -> Chunks:
    return [[(x["say"].strip(), (x.get("show") or x["say"]).strip()) for x in s["lines"]] for s in script["scenes"]]


def script_text(script: dict) -> str:
    return "\n".join(f"Scene {i} ({s['beat']}):\n" + "\n".join(
        f"  {j}: {x['say']}" + (f"  [caption: {x['show']}]" if x.get("show") else "") for j, x in enumerate(s["lines"]))
        for i, s in enumerate(script["scenes"]))


@step_type("script")
async def script(ctx: StepContext) -> dict:
    ch, topic, facts = channel(ctx), ctx.inputs["topic_pick"], ctx.inputs["research_facts"]
    lo, hi = word_range(ctx.config)
    v = {**channel_vars(ctx), **{k: topic[k] for k in ("topic", "angle", "hook_idea")}, "facts": facts_text(facts),
         "min_words": lo, "max_words": hi, "target_words": round((lo + hi) / 2),
         "min_seconds": ctx.config.video.min_seconds, "max_seconds": ctx.config.video.max_seconds,
         "feedback": feedback_block(ctx)}
    skill = (paths.skills_dir() / "script-writer" / "SKILL.md").read_text().split("---", 2)[2].strip()
    banned = banned_words(ch)

    def check(d: dict) -> list[str]:
        return script_problems(d, ctx.config, banned)

    p = project(ctx).ensure()
    kept = ctx.workdir / "script_edit.json"
    if ctx.feedback and kept.exists():  # sent back: repair the last version instead of starting over
        last = json.loads(kept.read_text())
        draft = {k: last[k] for k in ("title", "scenes")}
    else:
        # The editor sees the whole draft, so small faults in it need no extra round here.
        draft = await run_json(ctx, "script", v, system=skill)
    await ctx.progress(50, "editing")
    final = await run_json(ctx, "script_edit", {**v, "draft": script_text(draft)}, system=skill, check=check)
    for note in final["notes"]:
        await ctx.log(f"editor: {note}")
    out = {"title": final["title"], "scenes": final["scenes"]}
    p.write_json(p.chunks, to_chunks(out))
    ctx.conn.execute("update content set title=?, script_json=? where run_id=?",
                     (out["title"], json.dumps(out, ensure_ascii=False), ctx.run_id))
    return out


def kit_schemas() -> dict[str, dict]:
    return {f.stem: json.loads(f.read_text()) for f in sorted((paths.skills_dir() / "scene-kit" / "schemas").glob("*.json"))}


def board_schemas() -> dict[str, dict]:
    """What the storyboard fills in: everything but the shapes, which the illustrator adds later."""
    out = kit_schemas()
    for s in out.values():
        s["properties"].pop("shapes", None)
        s["required"] = [r for r in s["required"] if r != "shapes"]
    return out


def storyboard_problems(board: dict, script: dict, schemas: dict[str, dict], pictures: bool) -> list[str]:
    scenes, lines = board["scenes"], [len(s["lines"]) for s in script["scenes"]]
    if len(scenes) != len(lines):
        return [f"the script has {len(lines)} scenes but the storyboard has {len(scenes)}"]
    out = []
    for i, s in enumerate(scenes):
        t = s["template"]
        if t not in schemas:
            out.append(f"scene {i}: there is no template \"{t}\"; use one of {', '.join(schemas)}")
            continue
        for e in jsonschema.Draft202012Validator(schemas[t]).iter_errors(s["data"]):
            out.append(f"scene {i} ({t}) data/{'/'.join(map(str, e.absolute_path))}: {e.message[:200]}")
        if any(c >= lines[i] for c in s.get("cues", [])):
            out.append(f"scene {i}: cues {s['cues']} but its lines are numbered 0 to {lines[i] - 1}")
        for f in s.get("fx", []):
            if not (isinstance(f[0], (int, float)) and f[1] in ("pop", "click", "typing", "whoosh")
                    and isinstance(f[2], (int, float)) and 0 <= f[2] <= 1):
                out.append(f"scene {i}: fx {f} is not [second, sound, volume 0..1]")
        if t == "hook_title" and sum(len(r[0]) for r in s["data"].get("sub_runs", []) if r) > 46:
            out.append(f"scene {i}: sub_runs has more than 46 characters in all")
        if t == "image_caption" and not s.get("image_query"):
            out.append(f"scene {i}: image_caption needs an image_query")
        if t in ("image_caption", "drawing") and not s.get("plan_b"):
            out.append(f"scene {i}: {t} needs a plan_b")
        if t in ("hook_title", "drawing") and not s.get("art"):
            out.append(f"scene {i}: {t} needs `art`, what to draw")
        if t == "fact_card" and s["data"].get("icon", "none") == "none" and not s.get("image_query"):
            out.append(f"scene {i}: a fact_card without a picture needs an icon")
        if i and t == scenes[i - 1]["template"] != "drawing":
            out.append(f"scenes {i - 1} and {i} both use {t}")
        if (s["chap"] is None) != (i in (0, len(scenes) - 1)):
            out.append(f"scene {i}: chap must be " + ("null" if s["chap"] else "[badge, label]"))
    if scenes[0]["template"] != "hook_title":
        out.append("scene 0 must be hook_title")
    if scenes[-1]["template"] != "end_card":
        out.append("the last scene must be end_card")
    if len({s["template"] for s in scenes}) < 5:
        out.append("use at least five different templates")
    used = [s["template"] for s in scenes]
    if used.count("drawing") < 4:
        out.append(f"only {used.count('drawing')} drawings; show at least 4 scenes as a drawing")
    for t in ("fact_card", "myth_fact"):
        if used.count(t) > 1:
            out.append(f"more than one {t} scene; draw or compare instead")
    n = sum(1 for s in scenes if s.get("image_query"))
    if pictures and n < 2:
        out.append(f"only {n} scenes have an image_query; a video needs at least 2 photos")
    if not pictures and (n or any(s["template"] == "image_caption" for s in scenes)):
        out.append("this channel uses no pictures: no image_caption and no image_query")
    return out[:15]


@step_type("storyboard")
async def storyboard(ctx: StepContext) -> dict:
    text, facts = ctx.inputs["script"], ctx.inputs["research_facts"]
    schemas = board_schemas()
    pictures = ctx.config.video.visual_sources != "none"
    fb, kept = feedback_block(ctx), ctx.workdir / "storyboard.json"
    if fb and kept.exists():
        fb += "\n\nYour last storyboard:\n" + kept.read_text()
    return await run_json(ctx, "storyboard", {
        **channel_vars(ctx), "script": script_text(text), "facts": facts_text(facts),
        "templates": (paths.skills_dir() / "scene-kit" / "TEMPLATES.md").read_text(),
        "schemas": "\n".join(f"{k}: {json.dumps({x: y for x, y in v.items() if x in ('required', 'properties')}, ensure_ascii=False)}"
                             for k, v in schemas.items()),
        "image_scenes": "1 to 3" if pictures else "0", "bg_scenes": "1 or 2" if pictures else "0", "feedback": fb,
    }, check=lambda d: storyboard_problems(d, text, schemas, pictures))
