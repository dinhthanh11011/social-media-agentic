import asyncio
import json
import os
import shutil
from pathlib import Path

import pytest

from sma import paths
from sma.agents.terminals import TerminalHub
from sma.config.schema import AppConfig
from sma.events import EventBus
from sma.steps import bespoke
from sma.steps import render as step
from sma.steps.common import project
from sma.steps.media import kit_scene
from sma.video import qc, render
from sma.workflow.defs import parse_yaml
from sma.workflow.errors import StepFailed
from sma.workflow.steps import registry

from .test_writing import BOARD, INPUTS

slow = pytest.mark.skipif(not os.environ.get("SMA_SLOW"), reason="set SMA_SLOW=1: builds and renders with the real kit")


def test_make_video_is_valid_and_its_gate_follows_the_config():
    wf = parse_yaml((paths.workflows_dir() / "make_video.yaml").read_text(), set(registry()))
    last, cfg = wf.steps[-1], AppConfig()
    assert last.id == "caption_post" and last.gated(cfg)
    cfg.autonomy.publish_mode = "auto"
    assert not last.gated(cfg)


@pytest.fixture
def fake_kit(monkeypatch, tmp_path):
    seen = []

    async def binary(slot=0, log=None):
        seen.append(("slot", slot))
        return tmp_path / "scene-kit"

    async def one(p, fmt, exe, music_db=-5, on_progress=None):
        seen.append((fmt, str(exe)))
        on_progress(50)
        p.video(fmt).write_bytes(b"x")
        return render.RenderResult(p.video(fmt), fmt, -16.0, 70.0)
    monkeypatch.setattr(render, "kit_binary", binary)
    monkeypatch.setattr(render, "render", one)
    return seen


async def test_every_shape_is_rendered_in_the_slot(make_ctx, fake_kit):
    cfg = AppConfig()
    cfg.video.formats = ["9x16", "16x9"]
    ctx = make_ctx("render", config=cfg, slot_index=1)
    project(ctx).ensure()
    out = await step.render(ctx)
    assert [s[0] for s in fake_kit] == ["slot", "9x16", "16x9"] and fake_kit[0][1] == 1
    assert out["mp4"].endswith("video.mp4") and set(out["videos"]) == {"9x16", "16x9"}
    brand = json.loads(project(ctx).brand.read_text())
    assert brand["name"] == "WHY?" and brand["lang"] == "en"


async def test_render_uses_the_kit_of_the_run(make_ctx, fake_kit, tmp_path):
    exe = tmp_path / "own"
    exe.write_text("")
    ctx = make_ctx("render", {"scenes_bespoke": {"kit_exe": str(exe)}})
    project(ctx).ensure()
    await step.render(ctx)
    assert fake_kit == [("9x16", str(exe))]


async def test_bespoke_is_off_by_default_and_minds_the_budget(make_ctx, conn):
    assert await bespoke.scenes_bespoke(make_ctx("scenes_bespoke", INPUTS)) == {}
    cfg = AppConfig()
    cfg.video.render_mode = "auto"
    cfg.budget.per_video_cap_usd = 1.0
    ctx = make_ctx("scenes_bespoke", INPUTS, cfg)
    await ctx.cost("claude", 0.6)  # more than 40 % of the cap is gone: no bespoke hook
    project(ctx).write_json(project(ctx).scenes, BOARD["scenes"])
    assert await bespoke.scenes_bespoke(ctx) == {}


async def test_bespoke_failure_keeps_the_ready_made_hook(make_ctx, monkeypatch):
    cfg = AppConfig()
    cfg.video.render_mode = "bespoke"
    ctx = make_ctx("scenes_bespoke", INPUTS, cfg)
    p = project(ctx)
    p.write_json(p.scenes, BOARD["scenes"])

    async def fail(ctx, home, target, ready):
        p.write_json(p.scenes, [])
        raise StepFailed("does not build")
    monkeypatch.setattr(bespoke, "_draw", fail)
    assert await bespoke.scenes_bespoke(ctx) == {"fallback": True} and p.read_json(p.scenes) == BOARD["scenes"]


@slow
async def test_two_slots_render_at_once_at_the_right_loudness(make_ctx, conn):
    from sma.providers.tts.local import LocalTTS, installed
    from sma.video.captions import build_caps
    if not installed("en") and "SMA_VOICES" not in os.environ:
        os.environ["SMA_VOICES"] = str(Path.home() / "Library/Application Support/SocialAgentic/voices")
    cfg = AppConfig()
    cfg.video.min_seconds, cfg.video.max_seconds = 5, 60
    kit = paths.skills_dir() / "scene-kit" / "fixtures" / "en"
    chunks = [[["Rain slowly dissolves the rock.", "Rain slowly dissolves the rock."]]] * len(json.loads((kit / "scenes.json").read_text()))

    async def one(slot):
        p = project(make_ctx("render")).ensure()
        for f in ("scenes.json", "brand.json"):
            shutil.copy(kit / f, p.root)
        if (kit / "images").is_dir():
            shutil.copytree(kit / "images", p.images_dir, dirs_exist_ok=True)
        voice = await LocalTTS("en").synthesize([c[0][0] for c in chunks], "am_michael", "+0%", p.vo_dir)
        p.write_json(p.vo, voice.vo)
        p.write_json(p.caps, build_caps(chunks, voice.words))
        await render.render(p, "1x1", await render.kit_binary(slot))
        return await qc.technical(p.video("1x1"), "1x1", cfg)
    assert await asyncio.gather(one(0), one(1)) == [[], []]


@slow
async def test_bespoke_builds_the_scene_the_agent_wrote(make_ctx, conn, monkeypatch):
    monkeypatch.setattr(TerminalHub, "instance", TerminalHub(EventBus(conn)))

    class Agent:
        def __init__(self, hub, prompt, cwd, *a, **k):
            self.file = cwd / "src/templates/custom.rs"

        async def run(self, ctx):
            self.file.write_text(self.file.read_text().replace("hook_title::draw(d, at)", "{ let _ = at.t; hook_title::draw(d, at) }"))
    monkeypatch.setattr(bespoke, "ClaudeSession", Agent)
    cfg = AppConfig()
    cfg.video.render_mode = "bespoke"
    ctx = make_ctx("scenes_bespoke", INPUTS, cfg)
    p = project(ctx).ensure()
    p.write_json(p.scenes, [kit_scene(BOARD["scenes"][k], None, "@h") for k in (0, 3, -1)])
    p.write_json(p.vo, [])
    monkeypatch.setattr(type(p), "read_json", staticmethod(lambda f: [{"dur": 3}]))
    out = await bespoke.scenes_bespoke(ctx)
    assert Path(out["kit_exe"]).exists() and json.loads(p.scenes.read_text())[0]["template"] == "custom"
    assert not (ctx.run_dir / "kit-target").exists()


def test_bespoke_binary_runs_after_its_build_folder_is_gone(tmp_path):
    import subprocess
    build, home = tmp_path / "kit-target", tmp_path / "kit"
    build.mkdir(), home.mkdir()
    (build / "f.c").write_text("int answer(void) { return 42; }\n")
    (home / "m.c").write_text('#include <stdio.h>\nint answer(void);\nint main(void) { printf("%d", answer()); return 0; }\n')
    lib = build / "libfframes_dylib.dylib"
    subprocess.run(["clang", "-dynamiclib", "-o", lib, build / "f.c", "-install_name", lib], check=True)
    exe = home / "scene-kit"
    subprocess.run(["clang", "-o", exe, home / "m.c", lib], check=True)
    bespoke.keep_libraries(exe)
    subprocess.run(["rm", "-rf", build], check=True)
    assert subprocess.run([exe], capture_output=True, text=True, check=True).stdout == "42"


def test_bespoke_step_is_registered_as_itself():
    from sma.workflow.steps import registry
    assert registry()["scenes_bespoke"] is bespoke.scenes_bespoke


async def test_a_channel_that_posts_to_youtube_also_gets_a_wide_video(make_ctx, fake_kit, conn):
    from sma import repo
    ctx = make_ctx("render")  # the channel's own account is on TikTok: 9x16
    yt = repo.create_account(conn, repo.ensure_platform(conn, "youtube", "YouTube").id, "UC1", "Why? (YouTube)")
    conn.execute("update channel set also_post_to_json=? where id=?", (json.dumps([yt.id]), ctx.channel_id))
    project(ctx).ensure()
    out = await step.render(ctx)
    assert [s[0] for s in fake_kit if s[0] != "slot"] == ["9x16", "16x9"]
    assert out["mp4"].endswith("video.mp4") and set(out["videos"]) == {"9x16", "16x9"}
