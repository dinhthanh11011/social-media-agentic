"""scenes.json + sound -> one mp4 for every frame shape in `video.formats` and every shape the channel's platforms prefer."""
import asyncio
from pathlib import Path

from ..publish.calendar import channel_formats
from ..video import render as kit
from ..workflow.steps import StepContext, step_type
from .common import channel, project


@step_type("render")
async def render(ctx: StepContext) -> dict:
    p, ch, formats = project(ctx), channel(ctx), list(dict.fromkeys([*ctx.config.video.formats, *channel_formats(ctx.conn, ctx.channel_id)]))
    kit.write_brand(p, ch.name, ch.brand, ctx.config.content.language, ctx.config.video.characters == "recurring")
    own = ctx.inputs.get("scenes_bespoke", {}).get("kit_exe")
    exe = Path(own) if own and Path(own).exists() else await kit.kit_binary(ctx.slot_index or 0, ctx.log)
    for old in p.out_dir.glob("video*.mp4"):
        old.unlink()
    videos, loop = {}, asyncio.get_running_loop()
    for n, fmt in enumerate(formats):
        ctx.check_cancelled()
        shown = [-10.0]

        def report(pct: float, n=n, fmt=fmt) -> None:
            if pct - shown[0] >= 5:
                shown[0] = pct
                loop.create_task(ctx.progress((n + pct / 100) * 100 / len(formats), f"{fmt} {pct:.0f}%"))
        r = await kit.render(p, fmt, exe, on_progress=report)
        await ctx.artifact(r.video, "video", fmt)
        await ctx.log(f"{fmt}: {r.duration:.1f} s at {r.lufs:.1f} LUFS")
        videos[fmt] = str(r.video)
    return {"videos": videos, "mp4": videos[formats[0]], "duration": round(r.duration, 2), "lufs": r.lufs}
