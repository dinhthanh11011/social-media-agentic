import json

import pytest
from PIL import Image

from sma.steps import draw, media
from sma.steps.common import project
from sma.video import render as kit

from .test_writing import BOARD, INPUTS, SCRIPT

SHAPES = [{"kind": "rect", "w": 1000, "h": 860, "fill": "#123456"}, {"kind": "circle", "x": 500, "y": 400, "r": 200, "fill": "acc"},
          {"kind": "label", "x": 500, "y": 700, "text": "salt", "at": 1}]
ONE = {"shapes": SHAPES}
DRAWN = [0, 1, 4, 6, 7]


@pytest.fixture
def fake_kit(monkeypatch, tmp_path):
    async def binary(slot=0, log=None):
        return tmp_path / "scene-kit"

    async def run(exe, cmd, *args, cwd, **k):
        out = args[args.index("-o") + 1]
        assert cwd == out and not (cwd / "vo").exists()  # the kit reads the voice of the folder it runs in
        for t in args[:args.index("--scenes")]:
            Image.new("RGB", (1080, 1920)).save(out / f"{t}.png")
    monkeypatch.setattr(kit, "kit_binary", binary)
    monkeypatch.setattr(kit, "run", run)


def test_shape_problems():
    assert draw.shape_problems(SHAPES, 2) == []
    bad = [{"kind": "circle", "x": 1, "fill": "acc", "at": 1}, {"kind": "group", "at": 3, "shapes": [{"kind": "path", "d": "M0 0", "move": {"kind": "spin", "dx": 90}}]}]
    text = "\n".join(draw.shape_problems(bad, 2))
    assert "needs cx and cy" in text and "needs `r`" in text and "shape 1.0 (path) has neither" in text and "at 3" in text and "from the start" in text


async def test_drawings_are_looked_at_repaired_and_remembered(make_ctx, agent, fake_kit):
    better = [*SHAPES, {"kind": "circle", "x": 1, "y": 1, "r": 5, "fill": "crit"}]
    agent.answers = [*[ONE] * 5, {"fixes": [{"scene": 4, "problem": "too plain", "shapes": better}]}]
    ctx = make_ctx("visuals")
    out = await draw.illustrate(ctx, BOARD["scenes"], SCRIPT)
    assert sorted(out) == DRAWN and out[4] == better and out[1] == SHAPES
    assert "560 high" in agent.calls[0]["prompt"] and agent.calls[5]["tools"] == ["Read"]
    # A second round draws only what is new.
    board = json.loads(json.dumps(BOARD))
    board["scenes"][1]["art"] = "Something else entirely, with a red roof."
    agent.answers, agent.calls[:] = [ONE, {"fixes": []}], []
    again = await draw.illustrate(ctx, board["scenes"], SCRIPT)
    assert len(agent.calls) == 2 and again[4] == better


async def test_a_failed_drawing_becomes_a_card(make_ctx, agent, fake_kit, monkeypatch):
    async def some(ctx, scenes, script):
        return {0: SHAPES, 4: SHAPES}
    monkeypatch.setattr(media, "illustrate", some)
    ctx = make_ctx("visuals", {**INPUTS, "storyboard": BOARD})
    ctx.config.video.visual_sources = "none"
    out = await media.visuals(ctx)
    s = project(ctx).read_json(project(ctx).scenes)
    assert out["drawings"] == 2 and s[0]["data"]["shapes"] == SHAPES and s[4]["data"]["title"] == "Rain eats rock"
    assert s[1]["template"] == "fact_card" and s[1]["data"]["title"] == "Rain" and not any("art" in x for x in s)
