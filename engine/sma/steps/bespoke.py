"""An agent draws the opening scene for this one video. Costs about a dollar and some minutes, so it is a setting.

It works in a copy of the kit inside the run folder. Whatever goes wrong, the ready-made hook stays."""
import asyncio
import json
import shutil
from pathlib import Path

from ..agents import json_agent
from ..agents.claude_cli import ClaudeSession
from ..agents.terminals import TerminalHub
from ..video import render as kit
from ..workflow.errors import StepFailed
from ..workflow.steps import StepContext, step_type
from .common import channel, project
from .writing import script_text

CHECK = """#!/bin/bash
# Builds this copy of the kit and draws the opening scene.
set -e
cd "$(dirname "$0")"
CARGO_TARGET_DIR="$PWD/../kit-target" {box} {cargo} build --release --quiet --offline 2>&1 | grep -E -A12 '^error' | head -60 || true
[ "${{PIPESTATUS[0]}}" = 0 ]
cp ../kit-target/release/scene-kit scene-kit
rm -rf look
mkdir look
{box} ./scene-kit frame 0s 1s 2.5s -o look {args}
"""

# What an agent wrote is compiled and run without network, and may only write its own results.
BOX = """(version 1)
(allow default)
(deny network*)
(deny file-write*)
(allow file-write* (subpath "{target}") (subpath "{look}") (subpath "{project}") (subpath "/private/var/folders") (subpath "/dev"))
"""


def keep_libraries(exe: Path) -> None:
    """The kit links its frame library by an absolute path inside the build folder, which is deleted after this step.
    Copy the library next to the program and point the program at it, so that the render step can still run it."""
    import subprocess
    linked = subprocess.run(["otool", "-L", exe], capture_output=True, text=True, check=True).stdout.splitlines()[1:]
    for line in linked:
        lib = Path(line.strip().split(" (")[0])
        if lib.is_absolute() and "fframes" in lib.name and lib.exists():
            shutil.copyfile(lib, exe.parent / lib.name)
            subprocess.run(["install_name_tool", "-change", str(lib), f"@executable_path/{lib.name}", exe],
                           check=True, capture_output=True)
    subprocess.run(["codesign", "-f", "-s", "-", exe], check=True, capture_output=True)


@step_type("scenes_bespoke")
async def scenes_bespoke(ctx: StepContext) -> dict:
    mode, p = ctx.config.video.render_mode, project(ctx)
    if mode == "kit":
        return {}
    spent = ctx.conn.execute("select coalesce(sum(usd),0) s from cost_entry where run_id=?", (ctx.run_id,)).fetchone()["s"]
    if mode == "auto" and spent > ctx.config.budget.per_video_cap_usd * 0.4:
        await ctx.log("keeping the ready-made hook: too little of this video's budget is left for drawing one")
        return {}
    home, target = ctx.run_dir / "kit", ctx.run_dir / "kit-target"
    ready = json.loads(p.scenes.read_text())
    try:
        exe = await _draw(ctx, home, target, ready)
    except StepFailed as e:
        await ctx.log(f"keeping the ready-made hook: {e}")
        p.write_json(p.scenes, ready)
        return {"fallback": True}
    finally:
        await asyncio.to_thread(shutil.rmtree, target, True)
    return {"kit_exe": str(exe)}


async def _draw(ctx: StepContext, home: Path, target: Path, ready: list[dict]) -> Path:
    p, hub, script, topic = project(ctx), TerminalHub.instance, ctx.inputs["script"], ctx.inputs["topic_pick"]
    if hub is None:
        raise StepFailed("terminal hub not running")
    await kit.kit_binary(0, ctx.log)
    for d in (home, target):
        shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(kit.kit_dir(), home, ignore=shutil.ignore_patterns("target", "fixtures", "frames", "out"))
    await kit.run("cp", "-c", "-R", kit.cache_dir() / "kit-target-0", target, cwd=home)
    kit.write_brand(p, channel(ctx).name, channel(ctx).brand, ctx.config.content.language, ctx.config.video.characters == "recurring")
    p.write_json(p.scenes, [{**ready[0], "template": "custom"}, *ready[1:]])
    check, args = home / "check.sh", " ".join(f"'{a}'" for a in kit.inputs(p, "9x16") if "music" not in a and not a.endswith(".mp3"))
    rules = home / "box.sb"
    rules.write_text(BOX.format(target=target.resolve(), look=home.resolve() / "look", project=p.root.resolve()))
    box = f"/usr/bin/sandbox-exec -f '{rules}'"
    check.write_text(CHECK.format(cargo=shutil.which("cargo") or Path.home() / ".cargo/bin/cargo", args=args, box=box))
    check.chmod(0o755)

    def state() -> dict:
        return {f: f.read_bytes() for f in home.rglob("*") if f.is_file() and f.name not in ("custom.rs", "scene-kit") and not f.name.endswith(".dylib")
                and "look" not in f.relative_to(home).parts}
    before = state()
    prompt = json_agent.render("bespoke_hook", {
        "topic": topic["topic"], "angle": topic["angle"], "data": json.dumps(ready[0]["data"], ensure_ascii=False),
        "said": script_text({"scenes": script["scenes"][:1]}), "seconds": round(p.read_json(p.vo)[0]["dur"], 1)})
    await ClaudeSession(hub, prompt, home, json_agent.model_for(ctx, "bespoke_hook"),
                        ["Read", "Edit(src/templates/custom.rs)", "Write(src/templates/custom.rs)", "Bash(./check.sh)"],
                        title=f"run {ctx.run_id} · opening scene", lean=True).run(ctx)
    if state() != before:
        raise StepFailed("the agent changed more than its own scene")
    out = await kit.run(check, cwd=home)
    await asyncio.to_thread(keep_libraries, home / "scene-kit")
    exe = home / "scene-kit-boxed"  # the render runs it inside the box as well
    exe.write_text(f"#!/bin/bash\nexec {box} '{home}/scene-kit' \"$@\"\n")
    exe.chmod(0o755)
    look = await kit.run(exe, "inspect", *kit.inputs(p, "9x16"), cwd=p.root)
    if "no problems found" not in look and ("[S00]" in look or "[S" not in look):  # other scenes are not this agent's work
        raise StepFailed(f"the drawn scene has problems: {(look or out).strip()[-400:]}")
    for f in sorted((home / "look").glob("*.png")):
        await ctx.artifact(f, "image", f"opening {f.stem}")
    return exe
