"""`character`: where the channel's recurring character appears and in which mood (only when video.characters=recurring).
scene-kit draws the character itself, so it looks the same in every video; this step only directs it."""
import json

from ..agents.json_agent import run_json
from ..workflow.errors import StepFailed
from ..workflow.steps import StepContext, step_type
from .common import channel_vars

MOODS = {"curious", "surprised", "thinking", "happy", "wow", "skeptical", "wave"}


def _middle(scenes: list[dict]) -> tuple[int, int]:
    """How many scenes between the first and the last the character should appear on: 3 to 5, fewer in a short video."""
    room = (len(scenes) - 1) // 2
    return min(3, room), min(5, room)


def character_problems(d: dict, scenes: list[dict]) -> list[str]:
    out, last = [], len(scenes) - 1
    picked = sorted({m["scene"] for m in d["moods"] if 0 <= m["scene"] <= last})
    for m in d["moods"]:
        if m["mood"] not in MOODS:
            out.append(f"scene {m['scene']}: there is no mood \"{m['mood']}\"; use one of {', '.join(sorted(MOODS))}")
        if not 0 <= m["scene"] <= last:
            out.append(f"scene {m['scene']}: the scenes are numbered 0 to {last}")
    middle = [i for i in picked if 0 < i < last]
    lo, hi = _middle(scenes)
    if not lo <= len(middle) <= hi:
        out.append(f"the character is on {len(middle)} of the scenes between the first and the last; it should be on {lo} to {hi}")
    out += [f"scenes {a} and {b}: never two scenes in a row" for a, b in zip(middle, middle[1:]) if b == a + 1]
    return out


def normalize(d: dict, scenes: list[dict]) -> dict[str, str]:
    """Scene number (as text, like JSON keys) -> mood; the hook always has a face and the end card always waves."""
    last = len(scenes) - 1
    out = {str(m["scene"]): m["mood"] for m in d["moods"] if 0 <= m["scene"] <= last and m["mood"] in MOODS}
    out.setdefault("0", "curious")
    if scenes and scenes[-1].get("template") == "end_card":
        out[str(last)] = "wave"
    return dict(sorted(out.items(), key=lambda kv: int(kv[0])))


@step_type("character")
async def character(ctx: StepContext) -> dict:
    if ctx.config.video.characters != "recurring":
        return {}
    scenes, script = ctx.inputs["storyboard"]["scenes"], ctx.inputs["script"]
    listing = "\n".join(f"{i}: {s['template']}: " + " ".join(x["say"] for x in script["scenes"][i]["lines"])
                        for i, s in enumerate(scenes) if i < len(script["scenes"]))
    try:
        d = await run_json(ctx, "character", {**channel_vars(ctx), "scenes": listing},
                           check=lambda d: character_problems(d, scenes))
    except StepFailed as e:  # the character is a spice: the video goes on with it only on the hook and the end card
        await ctx.log(f"character: keeping the hook and the end card only ({str(e)[:200]})")
        d = {"moods": []}
    moods = normalize(d, scenes)
    await ctx.log("character: " + json.dumps(moods))
    return {"moods": moods}
