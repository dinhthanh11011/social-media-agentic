"""The sound and the pictures: voice -> captions, visuals, music."""
import asyncio
import shutil
from dataclasses import asdict

import httpx

from ..agents.json_agent import run_json
from ..providers import music as beds
from ..providers.tts import get_tts
from ..providers.tts.master import master
from ..providers.visuals import gemini_image, picture, stock
from ..video.captions import WordTime, build_caps
from ..workflow.errors import StepFailed
from ..workflow.steps import StepContext, step_type
from .common import channel_vars, project
from .draw import illustrate

NUDGE = 0.08  # a voice this much faster or slower still sounds natural


def change_rate(rate: str, factor: float) -> str:
    return f"{round(((1 + int(rate.strip().rstrip('%')) / 100) * factor - 1) * 100):+d}%"


@step_type("voice")
async def voice(ctx: StepContext) -> dict:
    v, p = ctx.config.video, project(ctx).ensure()
    lines = [" ".join(say for say, _ in scene) if scene else None for scene in p.read_json(p.chunks)]
    tts = get_tts(ctx.config, ctx.log)

    async def speak(rate: str):
        shutil.rmtree(p.vo_dir, ignore_errors=True)
        r = await tts.synthesize(lines, rate, p.vo_dir)
        return r, sum(x["dur"] for x in r.vo)

    res, total = await speak(v.tts_rate)
    await ctx.progress(60, f"{total:.0f} s of voice")
    need = max(v.min_seconds / total, min(1.0, v.max_seconds / total))  # wanted length / length
    if need != 1.0 and abs(1 - need) <= NUDGE:
        # Slightly off: speak a little faster or slower instead of writing a new script.
        rate = change_rate(v.tts_rate, 1 / need * (1.01 if need < 1 else 0.99))
        await ctx.log(f"{total:.1f} s is just outside {v.min_seconds}-{v.max_seconds} s; speaking again at {rate}")
        res, total = await speak(rate)
    if not v.min_seconds - 0.5 <= total <= v.max_seconds + 0.5:
        words = sum(len(w) for w in res.words.values())
        goal = (v.min_seconds + v.max_seconds) / 2
        note = (f"the spoken video lasts {total:.0f} seconds but must last {v.min_seconds} to {v.max_seconds}: "
                f"{'cut' if total > goal else 'add'} about {abs(round(words * (1 - goal / total)))} words")
        if ctx.auto_reruns < 1:
            return {"duration": round(total, 2), "rerun_from": "script", "rerun_note": note}
        raise StepFailed(note)
    await master([p.vo_dir / x["wav"] for x in res.vo])
    p.write_json(p.vo, res.vo)
    p.write_json(p.words, {i: [[w.word, round(w.start, 3), round(w.end, 3)] for w in ws] for i, ws in res.words.items()})
    for x in res.vo:
        await ctx.artifact(p.vo_dir / x["wav"], "audio", f"scene {x['i']}")
    spoken = sum(len(w) for w in res.words.values())
    await ctx.log(f"{tts.name} {tts.voice}: {total:.1f} s, {spoken / total:.2f} words a second")
    return {"duration": round(total, 2), "provider": tts.name, "voice": tts.voice, "words_per_second": round(spoken / total, 2)}


@step_type("captions")
async def captions(ctx: StepContext) -> dict:
    p = project(ctx)
    words = {int(i): [WordTime(*w) for w in ws] for i, ws in p.read_json(p.words).items()}
    caps = build_caps(p.read_json(p.chunks), words)
    p.write_json(p.caps, caps)
    return {"captions": sum(len(c or []) for c in caps)}


def _cut(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


def kit_scene(scene: dict, pic: tuple[str, str] | None, handle: str, shapes: list | None = None, mood: str | None = None) -> dict:
    """A storyboard scene as scene-kit reads it. Without its picture an `image_caption` or `drawing` becomes a `fact_card`.
    `mood`: the channel's character appears beside the captions in that mood (the `character` step)."""
    s = {k: v for k, v in scene.items() if k not in ("image_query", "plan_b", "art")}
    s["data"] = dict(s["data"])
    if mood:
        s["mascot"] = mood
    if shapes and s["template"] in ("drawing", "hook_title"):
        s["data"]["shapes"] = shapes
        if s["template"] == "drawing":
            return s  # a photo behind a drawing only disturbs it
    elif s["template"] == "drawing":
        s |= {"template": "fact_card", "data": scene["plan_b"]}
    if s["template"] == "image_caption":
        if pic:
            s["data"] |= {"image": pic[0], "credit": _cut(f"Photo: {pic[1]}", 90) if pic[1] else ""}
        else:
            s |= {"template": "fact_card", "data": scene["plan_b"]}
    elif pic:
        s["bg"] = pic[0]
    if s["template"] == "end_card":
        s["data"]["handle"] = _cut(handle, 30)
    return s


@step_type("visuals")
async def visuals(ctx: StepContext) -> dict:
    p, script, source = project(ctx).ensure(), ctx.inputs["script"], ctx.config.video.visual_sources
    scenes = ctx.inputs["storyboard"]["scenes"]
    for old in p.images_dir.iterdir():
        old.unlink()
    said = [" ".join(x.get("show") or x["say"] for x in s["lines"]) for s in script["scenes"]]
    wanted = {i: s["image_query"] for i, s in enumerate(scenes) if s.get("image_query")} if source != "none" else {}
    wanted = {i: q for i, q in wanted.items() if not scenes[i].get("art")}
    pics: dict[int, tuple[str, str]] = {}
    drawing = asyncio.create_task(illustrate(ctx, scenes, script))
    try:
        await _photos(ctx, source, wanted, scenes, said, pics)
        shapes = await drawing
    finally:
        drawing.cancel()
    handle = channel_vars(ctx)["handle"]
    moods = (ctx.inputs.get("character") or {}).get("moods", {})
    p.write_json(p.scenes, [kit_scene(s, pics.get(i), handle, shapes.get(i), moods.get(str(i))) for i, s in enumerate(scenes)])
    for name, _ in pics.values():
        await ctx.artifact(p.images_dir / name, "image", name)
    missing = len(wanted) - len(pics)
    await ctx.log(f"{len(shapes)} drawings, {len(pics)} photos, {missing} scenes without one")
    return {"images": len(pics), "drawings": len(shapes), "fallbacks": missing, "credits": sorted({c for _, c in pics.values() if c})}


async def _photos(ctx, source, wanted, scenes, said, pics) -> None:
    p = project(ctx)
    async with stock.client() as http:
        if source in ("stock", "both"):
            await _stock_round(ctx, http, wanted, scenes, said, pics)
        if source in ("ai_image", "both") and gemini_image.available():
            for i, query in wanted.items():
                if i in pics:
                    continue
                try:
                    data = await gemini_image.generate(http, f"{query}. It illustrates: {said[i]}")
                    if data:
                        picture.save_for_kit(data, p.images_dir / f"s{i:02}.jpg")
                        pics[i] = (f"s{i:02}.jpg", "")
                        await ctx.cost("gemini", gemini_image.USD_PER_IMAGE, 1)
                except httpx.HTTPStatusError as e:
                    if e.response.status_code == 429 or "limit: 0" in e.response.text:
                        # The free tier gives no (or no more) pictures today: asking again for every scene only adds 429s.
                        await ctx.log("generated pictures are not available now (Gemini quota); using stock pictures")
                        break
                    await ctx.log(f"scene {i}: no generated picture: {type(e).__name__} {str(e)[:150]}")
                except (httpx.HTTPError, OSError, ValueError) as e:
                    await ctx.log(f"scene {i}: no generated picture: {type(e).__name__} {str(e)[:150]}")


async def _stock_round(ctx, http, wanted, scenes, said, pics, final=False) -> None:
    """Search, let the agent look at the candidates, download its choices. Scenes left empty get one more search."""
    if not wanted:
        return
    p = project(ctx)
    found: dict[int, list[stock.Photo]] = {}
    memory = p.root / "photo-searches.json"  # the free services count every search, so a second round reuses them
    known = p.read_json(memory) if memory.exists() else {}

    async def search(q: str):
        return ([stock.Photo(**x) for x in known[q]], []) if q in known else await stock.search(http, q)
    for i, (photos, problems) in zip(wanted, await asyncio.gather(*(search(q) for q in wanted.values()))):
        found[i] = photos
        if photos:
            known[wanted[i]] = [asdict(x) for x in photos]
        for x in problems:
            await ctx.log(f"scene {i}: {x}")
    p.write_json(memory, known)
    rows = {i: f for i, f in found.items() if f}
    if not rows:
        return
    gate = asyncio.Semaphore(6)

    async def thumb(photo):
        async with gate:
            try:
                return await stock.download(http, photo.thumb)
            except (httpx.HTTPError, ValueError):
                return None
    sheet = ctx.workdir / f"candidates-{2 if final else 1}.jpg"
    tiles = {i: await asyncio.gather(*(thumb(x) for x in f)) for i, f in rows.items()}
    picture.candidate_sheet([(f"scene {i}", tiles[i]) for i in rows], sheet)
    await ctx.artifact(sheet, "image", "picture candidates")
    listing = "\n".join(f"Scene {i}: searched \"{wanted[i]}\"; tiles 0 to {len(f) - 1}; "
                        f"{'full screen picture' if scenes[i]['template'] == 'image_caption' else 'dimmed picture behind text'}; "
                        f"the voice says: \"{said[i]}\"" for i, f in rows.items())

    def check(d: dict) -> list[str]:
        return [f"scene {x['scene']}: there is no tile {x['choice']}" for x in d["picks"]
                if x["scene"] not in rows or (x["choice"] is not None and x["choice"] >= len(rows[x["scene"]]))]
    picks = (await run_json(ctx, "picture_pick", {"sheet": str(sheet), "scenes": listing}, tools=["Read"], check=check))["picks"]

    async def take(x: dict) -> None:
        i = x["scene"]
        photo = rows[i][x["choice"]]
        for url in photo.urls:
            try:
                async with gate:
                    data = await stock.download(http, url)
                out = p.images_dir / f"s{i:02}.jpg"
                await asyncio.to_thread(picture.save_for_kit, data, out, x.get("focus_x", 0.5))
                pics[i] = (out.name, photo.credit)
                return
            except Exception as e:  # any broken download or file: try the next size
                await ctx.log(f"scene {i}: {photo.source} picture failed: {type(e).__name__} {str(e)[:120]}")
    await asyncio.gather(*(take(x) for x in picks if x["choice"] is not None))
    if not final:
        again = {x["scene"]: x["better_query"] for x in picks if x["choice"] is None and x.get("better_query")}
        await _stock_round(ctx, http, again, scenes, said, pics, final=True)


@step_type("music")
async def music(ctx: StepContext) -> dict:
    p = project(ctx).ensure()
    p.music.unlink(missing_ok=True)
    if not ctx.config.video.music:
        return {"credit": None}
    topic = ctx.inputs["topic_pick"]["topic"]
    title = str(ctx.params.get("track") or beds.pick(topic))
    try:
        shutil.copyfile(await beds.fetch(title), p.music)
    except (httpx.HTTPError, RuntimeError, OSError) as e:  # TimeoutError is an OSError
        await ctx.log(f"\"{title}\" is not available ({type(e).__name__}); composing a bed here")
        await beds.compose(topic, ctx.config.video.max_seconds + 15, p.music)
        return {"track": "composed", "credit": None}
    return {"track": title, "credit": beds.credit(title)}
