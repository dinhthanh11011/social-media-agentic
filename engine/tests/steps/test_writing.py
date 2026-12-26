import copy
import json

import pytest

from sma.agents.json_agent import load_schema, problems_of
from sma.config.schema import AppConfig
from sma.steps import writing
from sma.video.project import VideoProject

from .test_research import FACTS, TOPIC

LINE = {"say": "salt stays in the sea forever"}  # 6 words
SCRIPT = {"title": "T", "scenes": [
    {"beat": b, "lines": [LINE] * n} for b, n in [("hook", 2), ("raise", 4), *[("step", 4)] * 4, ("turn", 4), ("payoff", 4), ("close", 2)]]}
EDIT = {"notes": ["tighter hook"], **SCRIPT}
INPUTS = {"topic_pick": TOPIC, "research_facts": FACTS, "script": SCRIPT}
FACT = {"template": "fact_card", "chap": ["01", "Cause"], "data": {"title": "Rain", "icon": "drop", "body": "It dissolves rock"}}
PIC = {"template": "image_caption", "chap": ["01", "Cause"], "image_query": "salt flat", "data": {"image": "auto", "caption": "Salt"},
       "plan_b": {"title": "Salt stays", "body": "Only water leaves."}}
DRAW = {"template": "drawing", "chap": ["01", "Cause"], "data": {"title": "Rain eats rock"}, "plan_b": {"title": "Rain", "body": "It eats rock."},
        "art": "A grey rock in the rain, blue drops fall on it and white grains wash off."}
BOARD = {"scenes": [
    {"template": "hook_title", "chap": None, "data": {"line1": "Why is the sea", "keyword": "SALTY?"},
     "art": "A wave with a salt shaker floating on it."},
    DRAW, PIC, {**FACT, "image_query": "rain on rock"}, DRAW,
    {"template": "myth_fact", "chap": ["02", "Myth"], "data": {"myth": "a", "fact": "b"}, "image_query": "river"},
    DRAW, {**DRAW, "cues": [0, 2]},
    {"template": "end_card", "chap": None, "data": {"cta": "Follow"}}]}


def test_the_fixtures_are_valid():
    assert writing.script_problems(SCRIPT, AppConfig(), []) == []
    assert problems(BOARD) == []


def problems(board, pictures=True):
    return writing.storyboard_problems(board, SCRIPT, writing.board_schemas(), pictures)


async def test_script_is_drafted_edited_and_written_as_chunks(make_ctx, agent, conn):
    ctx = make_ctx("script", INPUTS)
    conn.execute("insert into content(channel_id, run_id, topic) values (?,?,'t')", (ctx.channel_id, ctx.run_id))
    agent.answers = [SCRIPT, EDIT]
    out = await writing.script(ctx)
    assert out == SCRIPT and [c["model"] for c in agent.calls] == ["opus", "opus"]
    assert "Write for the ear" in agent.calls[0]["system"] or "You write for the ear" in agent.calls[0]["system"]
    chunks = json.loads(VideoProject.of_run(ctx.run_dir).chunks.read_text())
    assert len(chunks) == 9 and chunks[0][0] == [LINE["say"], LINE["say"]]
    assert conn.execute("select title from content").fetchone()[0] == "T"


async def test_script_length_guard(make_ctx, agent):
    short = copy.deepcopy(EDIT)
    for s in short["scenes"]:
        s["lines"] = s["lines"][:1]
    agent.answers = [SCRIPT, short, EDIT]
    await writing.script(make_ctx("script", INPUTS))
    assert "54 spoken words, about 18 seconds" in agent.calls[2]["prompt"]


async def test_feedback_repairs_the_last_version(make_ctx, agent):
    ctx = make_ctx("script", INPUTS, feedback=["the voice took 97 seconds; cut 20 words"])
    (ctx.workdir / "script_edit.json").write_text(json.dumps(EDIT))
    agent.answers = [EDIT]
    await writing.script(ctx)
    assert len(agent.calls) == 1 and "cut 20 words" in agent.calls[0]["prompt"]


@pytest.mark.parametrize("line, words", [
    ({"say": "it holds 35 grams"}, "spoken words"),
    ({"say": "we delve into salt"}, "never says"),
    ({"say": "one two three four five six seven eight nine ten"}, "split it"),
    ({"say": "..."}, "nothing to say")])
def test_unspeakable_lines(line, words):
    s = copy.deepcopy(SCRIPT)
    s["scenes"][3]["lines"][1] = line
    assert any(words in p for p in writing.script_problems(s, AppConfig(), ["delve"]))


async def test_storyboard_rejects_unknown_template():
    b = copy.deepcopy(BOARD)
    b["scenes"][1]["template"] = "hologram"
    assert "no template" in problems(b)[0]
    assert await problems_of(b, load_schema("storyboard"), None)


def test_storyboard_count_must_match_script():
    assert "9 scenes" in problems({"scenes": BOARD["scenes"][:-1]})[0]


@pytest.mark.parametrize("change, words", [
    (lambda s: s[3]["data"].pop("body"), "body"),
    (lambda s: s[1].pop("art"), "needs `art`"),
    (lambda s: s[4].update(FACT), "drawings"),
    (lambda s: s[7].update(cues=[9]), "cues"),
    (lambda s: s[2].pop("image_query"), "image_query"),
    (lambda s: s[3].update(template="image_caption", data=s[2]["data"]), "both use"),
    (lambda s: s[0].update(chap=["1", "x"]), "chap"),
    (lambda s: s[1].update(fx=[[1, "boom", 0.5]]), "fx")])
def test_storyboard_problems(change, words):
    b = copy.deepcopy(BOARD)
    change(b["scenes"])
    assert any(words in p for p in problems(b)), problems(b)


def test_no_pictures_when_the_channel_wants_none():
    assert "no pictures" in problems(BOARD, pictures=False)[0]


async def test_storyboard_step(make_ctx, agent):
    agent.answers = [BOARD]
    assert await writing.storyboard(make_ctx("storyboard", INPUTS)) == BOARD
    assert "maxLength" in agent.calls[0]["prompt"] and agent.calls[0]["model"] == "opus"


async def test_storyboard_prompt_carries_the_playbook(make_ctx, agent, conn):
    ctx = make_ctx("storyboard", INPUTS)
    conn.execute("update channel set playbook_md='Hooks with a question win' where id=?", (ctx.channel_id,))
    agent.answers = [BOARD]
    await writing.storyboard(ctx)
    assert "Hooks with a question win" in agent.calls[0]["prompt"]


async def test_the_experiment_hint_reaches_script_and_storyboard(make_ctx, agent, conn):
    exp = {"experiment": {"id": 1, "variant": "B", "dimension": "hook", "hint": "open on a surprising number"}}
    ctx = make_ctx("script", INPUTS, params=exp)
    conn.execute("insert into content(channel_id, run_id, topic) values (?,?,'t')", (ctx.channel_id, ctx.run_id))
    agent.answers = [SCRIPT, EDIT, BOARD]
    await writing.script(ctx)
    await writing.storyboard(make_ctx("storyboard", INPUTS, params=exp))
    assert all("open on a surprising number" in c["prompt"] for c in agent.calls[:1] + agent.calls[2:])
    agent.calls.clear()
    agent.answers = [BOARD]
    await writing.storyboard(make_ctx("storyboard", INPUTS))
    assert "This video tests" not in agent.calls[0]["prompt"]


def test_script_prompt_has_loop_and_hook_rules():
    from sma.agents import json_agent
    text = (json_agent.HERE / "prompts" / "script.md").read_text()
    assert "The first two seconds must make a viewer stay" in text
    assert "The last sentence leads back into the first" in text
