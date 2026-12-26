from pathlib import Path

from sma.config.schema import AppConfig
from sma.steps import character as ch
from sma.steps.media import kit_scene
from sma.video import render as kit
from sma.video.project import VideoProject
from sma.workflow import steps
from sma.workflow.defs import parse_yaml

SCRIPT = {"scenes": [{"lines": [{"say": f"Line {i}."}]} for i in range(9)]}
BOARD = {"scenes": [{"template": t, "data": {}} for t in
                    ["hook_title", "fact_card", "big_number", "fact_card", "myth_fact", "list_3", "quote", "fact_card", "end_card"]]}


def recurring() -> AppConfig:
    cfg = AppConfig()
    cfg.video.characters = "recurring"
    return cfg


async def test_off_makes_no_call(make_ctx, agent):
    out = await ch.character(make_ctx("character", inputs={"script": SCRIPT, "storyboard": BOARD}))
    assert out == {} and agent.calls == []


async def test_recurring_returns_moods(make_ctx, agent):
    agent.answers = [{"moods": [{"scene": 0, "mood": "surprised"}, {"scene": 2, "mood": "wow"}, {"scene": 4, "mood": "skeptical"},
                                {"scene": 6, "mood": "thinking"}, {"scene": 8, "mood": "happy"}]}]
    out = await ch.character(make_ctx("character", inputs={"script": SCRIPT, "storyboard": BOARD}, config=recurring()))
    assert out == {"moods": {"0": "surprised", "2": "wow", "4": "skeptical", "6": "thinking", "8": "wave"}}
    assert "Line 4." in agent.calls[0]["prompt"] and "myth_fact" in agent.calls[0]["prompt"]


def test_check_rejects_unknown_mood_and_range():
    probs = ch.character_problems({"moods": [{"scene": 0, "mood": "angry"}, {"scene": 12, "mood": "wow"}]}, BOARD["scenes"])
    assert any("angry" in p for p in probs) and any("12" in p for p in probs)


def test_check_wants_a_few_middle_scenes_never_two_in_a_row():
    two = {"moods": [{"scene": 3, "mood": "wow"}, {"scene": 4, "mood": "happy"}]}
    probs = ch.character_problems(two, BOARD["scenes"])
    assert any("in a row" in p for p in probs) and any("should be on 3 to 4" in p for p in probs)  # 7 middle scenes: at most 4 apart
    good = {"moods": [{"scene": 1, "mood": "wow"}, {"scene": 3, "mood": "happy"}, {"scene": 5, "mood": "thinking"}]}
    assert ch.character_problems(good, BOARD["scenes"]) == []


def test_end_card_gets_wave_and_hook_a_face():
    out = ch.normalize({"moods": [{"scene": 3, "mood": "wow"}]}, BOARD["scenes"])
    assert out == {"0": "curious", "3": "wow", "8": "wave"}


def test_kit_scene_sets_mascot():
    s = {"template": "fact_card", "data": {"title": "t", "body": "b"}}
    assert kit_scene(s, None, "@why", mood="wow")["mascot"] == "wow"
    assert "mascot" not in kit_scene(s, None, "@why")


def test_brand_has_mascot_when_recurring(tmp_path: Path):
    p = VideoProject(tmp_path).ensure()
    kit.write_brand(p, "Why?", {}, "en", mascot=True)
    assert p.read_json(p.brand)["mascot"] is True
    kit.write_brand(p, "Why?", {}, "en")
    assert "mascot" not in p.read_json(p.brand)


def test_workflow_yaml_has_character_before_visuals():
    path = Path(__file__).resolve().parents[3] / "workflows" / "make_video.yaml"
    wf = parse_yaml(path.read_text(), set(steps.registry()))
    by = {s.id: s for s in wf.steps}
    assert by["character"].needs == ["script", "storyboard"] and "character" in by["visuals"].needs


async def test_failed_character_step_keeps_the_video(make_ctx, agent):
    bad = {"moods": [{"scene": 3, "mood": "wow"}, {"scene": 4, "mood": "happy"}]}  # two in a row, too few
    agent.answers = [bad] * 3
    out = await ch.character(make_ctx("character", inputs={"script": SCRIPT, "storyboard": BOARD}, config=recurring()))
    assert out == {"moods": {"0": "curious", "8": "wave"}}
