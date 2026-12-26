import json
import subprocess

import pytest

from sma.config.schema import AppConfig
from sma.steps import qc as step
from sma.steps.common import project
from sma.video import qc
from sma.workflow.errors import StepFailed

from .test_writing import BOARD, INPUTS

N = len(BOARD["scenes"])
IN = {**INPUTS, "storyboard": BOARD, "render": {"mp4": "/x/video.mp4", "videos": {"9x16": "/x/video.mp4", "16x9": "/x/video-16x9.mp4"}},
      "music": {"credit": "Music: M"}, "visuals": {"credits": ["Ann / CC BY 4.0"]},
      "qc": {"passed": True, "score": 7.5, "issues": [{"scene": 1, "problem": "p", "fix": "f"}]}}


def clip(path, size="1080x1920", secs=6, sound="sine=frequency=300:sample_rate=48000", volume="-13dB", picture="testsrc2"):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"{picture}{':' if '=' in picture else '='}s={size}:r=30:d={secs}", "-f", "lavfi", "-i", sound,
                    "-t", str(secs), "-af", f"volume={volume}", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", path], check=True)
    return path


@pytest.fixture
def cfg():
    c = AppConfig()
    c.video.min_seconds, c.video.max_seconds = 5, 8
    return c


async def test_technical_accepts_a_good_file(tmp_path, cfg):
    got = await qc.technical(clip(tmp_path / "a.mp4", volume="5dB"), "9x16", cfg)
    assert got == []


async def test_technical_flags_what_is_wrong(tmp_path, cfg):
    small = " ".join(await qc.technical(clip(tmp_path / "a.mp4", "320x240", 3), "9x16", cfg))
    assert "320x240" in small and "it lasts" in small and "loudness" in small
    dead = " ".join(await qc.technical(clip(tmp_path / "b.mp4", sound="anullsrc=r=48000", picture="color=black"), "9x16", cfg))
    assert "black picture" in dead and "silence" in dead
    assert "missing" in (await qc.technical(tmp_path / "none.mp4", "9x16", cfg))[0]


@pytest.fixture
def ready(make_ctx, monkeypatch):
    def go(**kw):
        ctx = make_ctx("qc", IN, **kw)
        p = project(ctx).ensure()
        p.write_json(p.vo, [{"i": i, "dur": 6 / N, "text": "x", "wav": "x"} for i in range(N)])
        p.write_json(p.scenes, BOARD["scenes"])
        clip(p.video("9x16"), "270x480")

        async def fine(*a):
            return []
        monkeypatch.setattr(qc, "technical", fine)
        return ctx
    return go


BAD = {"score": 4, "issues": [{"scene": 2, "problem": "wrong picture", "fix": "show salt"}], "fix_from": "storyboard"}


async def test_low_score_sends_back_with_the_fixes_until_the_limit(ready, agent):
    agent.answers = [BAD]
    ctx = ready()
    out = await step.qc(ctx)
    assert out["rerun_from"] == "storyboard" and "show salt" in out["rerun_note"] and project(ctx).strip("9x16").exists()
    agent.answers = [BAD]
    last = await step.qc(ready(auto_reruns=2))
    assert "rerun_from" not in last and last["passed"] is False


async def test_good_score_passes(ready, agent):
    agent.answers = [{"score": 8, "issues": [], "fix_from": None}]
    assert (await step.qc(ready()))["passed"] and agent.calls[0]["tools"] == ["Read"]


async def test_broken_file_stops_the_run(ready, agent, monkeypatch):
    ctx = ready()

    async def broken(*a):
        return ["9x16: black picture at 1 s"]
    monkeypatch.setattr(qc, "technical", broken)
    with pytest.raises(StepFailed, match="black picture"):
        await step.qc(ctx)
    assert not agent.calls


async def test_caption_post_fills_the_content_row(make_ctx, agent, conn):
    post = {"caption": "What tastes salty?", "hashtags": ["sea", "salt", "why"], "cover_text": "SALTY?", "youtube_title": "Why?",
            "youtube_description": "D"}
    agent.answers = [post] * 3
    ctx = make_ctx("caption_post", IN)
    out = await step.caption_post(ctx)
    row = conn.execute("select * from content").fetchone()
    assert row["id"] == out["content_id"] and row["ai_label"] == 1 and row["status"] == "needs_review" and row["video_path"] == "/x/video.mp4"
    # The caption a person edits holds no credits: they are kept apart and added when the post goes out.
    assert row["caption"] == "What tastes salty?" and json.loads(row["credits_json"]) == ["Music: M", "Photo: Ann / CC BY 4.0"]
    assert "Photo: Ann / CC BY 4.0" in out["youtube_description"] and row["youtube_description"] == out["youtube_description"]
    assert json.loads(row["videos_json"]) == {"9x16": "/x/video.mp4", "16x9": "/x/video-16x9.mp4"}
    assert row["qc_score"] == 7.5 and json.loads(row["qc_issues_json"])[0]["scene"] == 1
    ctx.inputs = {**IN, "qc": {"passed": False}}
    await step.caption_post(ctx)
    assert [r["status"] for r in conn.execute("select status from content")] == ["needs_review"]
    ctx.inputs, ctx.config.autonomy.publish_mode = IN, "auto"
    await step.caption_post(ctx)
    assert conn.execute("select status from content").fetchone()["status"] == "ready"


def test_hashtags_are_cleaned():
    assert step.clean_hashtags(["bonecondu\u00adction", "#Science", " space tag ", "#", "zero\u200bwidth", "science"]) == \
        ["#boneconduction", "#Science", "#spacetag", "#zerowidth"]


async def test_the_searchable_youtube_title_is_kept(make_ctx, agent, conn):
    agent.answers = [{"caption": "c", "hashtags": ["sea", "salt", "science"], "cover_text": "SALTY?",
                      "youtube_title": "Why is the sea salty?", "youtube_description": "D"}]
    await step.caption_post(make_ctx("caption_post", IN))
    assert conn.execute("select youtube_title from content").fetchone()["youtube_title"] == "Why is the sea salty?"


async def test_every_rendered_shape_is_measured(ready, agent, monkeypatch):
    ctx, seen = ready(), []

    async def fine(path, fmt, cfg):
        seen.append(fmt)
        return []
    monkeypatch.setattr(qc, "technical", fine)
    agent.answers = [{"score": 8, "issues": [], "fix_from": None}]
    await step.qc(ctx)
    assert sorted(seen) == ["16x9", "9x16"]  # what the render made, not only video.formats
