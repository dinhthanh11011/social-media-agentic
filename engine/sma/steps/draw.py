"""Illustrations made for one video: an agent writes the shapes of each scene, then looks at the rendered result and repairs it."""
import asyncio
import hashlib
import json

from PIL import Image

from ..agents.json_agent import run_json
from ..providers.visuals import picture
from ..video import render as kit
from ..workflow.errors import RetryLater, StepFailed
from ..workflow.steps import StepContext
from .common import channel, project
from .writing import kit_schemas, script_text

SIZE = {"hook_title": 560, "drawing": 860}
PLACE = {"hook_title": "It stands free on a nearly black page under the title of the cover: no backdrop, no ground that ends in a hard edge.",
         "drawing": "It fills a framed picture: start with a backdrop that covers the whole canvas."}


def _key(scene: dict, lines: str) -> str:
    return hashlib.sha256(json.dumps([scene["template"], scene["data"], scene["art"], lines], ensure_ascii=False).encode()).hexdigest()[:16]


def _title(scene: dict) -> str:
    d = scene["data"]
    return d.get("title") or f"{d.get('line1', '')} {d.get('keyword', '')}".strip()


def shape_problems(shapes: list[dict], lines: int, title: str = "") -> list[str]:
    out = []

    def look(s: dict, where: str) -> None:
        need = {"path": ["d"], "circle": ["r"], "ellipse": ["w", "h"], "rect": ["w", "h"], "label": ["text"], "group": ["shapes"]}[s["kind"]]
        out.extend(f"{where} ({s['kind']}) needs `{n}`" for n in need if not s.get(n))
        if s["kind"] not in ("group", "label") and not s.get("fill") and not s.get("stroke"):
            out.append(f"{where} ({s['kind']}) has neither fill nor stroke")
        if s["kind"] == "label" and title and s.get("text", "").casefold().strip(" .?!") in title.casefold() and len(s["text"].split()) > 1:
            out.append(f"{where}: the label repeats the title; remove it")
        if s["kind"] == "path" and (m := s.get("move")) and m["kind"] in ("spin", "pulse") and not {"cx", "cy"} <= m.keys():
            out.append(f"{where} (path) with {m['kind']} needs cx and cy")
        if s.get("at", 0) >= max(1, lines):
            out.append(f"{where}: at {s['at']}, but the lines are numbered 0 to {lines - 1}")
        for k, x in enumerate(s.get("shapes", [])):
            look(x, f"{where}.{k}")
    for k, s in enumerate(shapes):
        look(s, f"shape {k}")
    if shapes and all(s.get("at", 0) for s in shapes):
        out.append("nothing is there from the start; the subject needs `at` 0")
    return out[:12]


async def illustrate(ctx: StepContext, scenes: list[dict], script: dict) -> dict[int, list[dict]]:
    """Scene number -> shapes. A scene whose drawing fails is left out; a drawing whose scene did not change is kept."""
    p, spec = project(ctx).ensure(), kit_schemas()["drawing"]["properties"]["shapes"]
    lines = {i: script_text({"scenes": [script["scenes"][i]]}) for i, s in enumerate(scenes) if s.get("art") and s["template"] in SIZE}
    memory = p.root / "drawings.json"
    known = p.read_json(memory) if memory.exists() else {}
    done = {i: known[_key(scenes[i], t)] for i, t in lines.items() if _key(scenes[i], t) in known}
    new = [i for i in lines if i not in done]
    if not new:
        return done
    schema = {"type": "object", "additionalProperties": False, "required": ["shapes"], "properties": {"shapes": spec}}
    others = "\n".join(f"- scene {i}: {scenes[i]['art']}" for i in lines)
    gate = asyncio.Semaphore(3)

    async def one(i: int) -> None:
        s = scenes[i]
        async with gate:
            try:
                r = await run_json(ctx, "illustrate", {
                    "art": s["art"], "height": SIZE[s["template"]], "place": PLACE[s["template"]], "lines": lines[i], "others": others,
                    "title": _title(s)}, schema=schema, check=lambda d: shape_problems(d["shapes"], len(script["scenes"][i]["lines"]), _title(s)))
                done[i] = r["shapes"]
            except StepFailed as e:
                await ctx.log(f"scene {i}: no drawing: {str(e)[:200]}")
    await asyncio.gather(*(one(i) for i in new))
    drawn = [i for i in new if i in done]
    try:
        await _second_look(ctx, scenes, script, done, drawn, schema, lines)
    except RetryLater:
        raise
    except Exception as e:  # the first version is still a drawing
        await ctx.log(f"the drawings were not checked: {type(e).__name__} {str(e)[:300]}")
    p.write_json(memory, known | {_key(scenes[i], lines[i]): done[i] for i in drawn})
    return done


async def _second_look(ctx, scenes, script, done, drawn, schema, lines) -> None:
    if not drawn:
        return
    p, ch = project(ctx), channel(ctx)
    kit.write_brand(p, ch.name, ch.brand, ctx.config.content.language, ctx.config.video.characters == "recurring")
    exe, home = await kit.kit_binary(0, ctx.log), ctx.workdir / "look"
    home.mkdir(parents=True, exist_ok=True)

    async def sheet(which: list[int], name: str):
        # Run where no vo.json or caps.json lies around: without a voice every scene lasts 4 seconds and shows all its parts.
        some = [{"template": scenes[i]["template"], "min": 4, "data": {**scenes[i]["data"], "shapes": done[i]}} for i in which]
        p.write_json(home / "scenes.json", some)
        for f in home.glob("*.png"):
            f.unlink()
        times = [f"{4 * k + 2.3:.1f}s" for k in range(len(which))]  # not a whole second: a turning part would look unmoved
        await kit.run(exe, "frame", *times, "--scenes", home / "scenes.json", "--brand", p.brand, "-o", home, cwd=home)
        tiles = []
        for t in times:
            im = Image.open(home / f"{t}.png").convert("RGB")
            tiles.append(im.crop((0, 0, im.width, int(im.height * 0.72))).resize((540, int(540 * im.height * 0.72 / im.width))))
        out = ctx.workdir / name
        picture.tile_sheet([f"scene {i}" for i in which], tiles, out)
        await ctx.artifact(out, "image", "drawings")
        return out
    first = await sheet(drawn, "drawings.jpg")
    fixes = {"type": "object", "additionalProperties": False, "required": ["fixes"], "properties": {"fixes": {"type": "array", "maxItems": len(drawn), "items": {
        "type": "object", "additionalProperties": False, "required": ["scene", "problem", "shapes"],
        "properties": {"scene": {"enum": drawn}, "problem": {"type": "string", "maxLength": 300}, "shapes": schema["properties"]["shapes"]}}}}}
    r = await run_json(ctx, "illustrate_check", {
        "sheet": str(first), "scenes": "\n\n".join(
            f"Scene {i}, canvas 1000 x {SIZE[scenes[i]['template']]}. {PLACE[scenes[i]['template']]}\nWanted: {scenes[i]['art']}\n{lines[i]}\n"
            f"shapes: {json.dumps(done[i], ensure_ascii=False)}" for i in drawn)},
        schema=fixes, tools=["Read"], check=lambda d: [f"scene {f['scene']}: {x}" for f in d["fixes"]
                                                       for x in shape_problems(f["shapes"], len(script["scenes"][f["scene"]]["lines"]), _title(scenes[f["scene"]]))])
    for f in r["fixes"]:
        done[f["scene"]] = f["shapes"]
        await ctx.log(f"scene {f['scene']} redrawn: {f['problem']}")
    if r["fixes"]:
        await sheet(drawn, "drawings-2.jpg")
