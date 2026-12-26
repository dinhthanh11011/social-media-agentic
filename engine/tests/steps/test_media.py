import array
import io
import json
import math

import httpx
import pytest
from PIL import Image

from sma.config.schema import AppConfig
from sma.providers import music as beds
from sma.providers.tts.base import RATE, TTSResult, write_wav
from sma.providers.tts.master import loudness
from sma.providers.visuals import picture, stock
from sma.steps import media
from sma.steps.common import project
from sma.video.captions import WordTime
from sma.workflow.errors import StepFailed

from .test_writing import BOARD, INPUTS, PIC, SCRIPT

PHOTOS = {"scenes": [PIC if s["template"] == "drawing" and 1 < i < 7 else s for i, s in enumerate(BOARD["scenes"])]}


@pytest.fixture(autouse=True)
def no_drawings(monkeypatch):
    async def none(*a):
        return {}
    monkeypatch.setattr(media, "illustrate", none)


class FakeTTS:
    name, voice = "fake", "v"

    def __init__(self, seconds):
        self.seconds, self.rates = seconds, []

    async def synthesize(self, lines, rate, out_dir):
        out_dir.mkdir(parents=True, exist_ok=True)
        self.rates.append(rate)
        sec = self.seconds / len(lines) * 1.08 / (1 + int(rate[:-1]) / 100)
        res = TTSResult()
        for i, t in enumerate(lines):
            write_wav(out_dir / f"vo-{i}.wav", array.array("h", (int(3000 * math.sin(k * 0.05)) for k in range(int(0.4 * RATE)))))
            ws = t.split()
            res.vo.append({"i": i, "dur": round(sec, 3), "text": t, "wav": f"vo-{i}.wav"})
            res.words[i] = [WordTime(w, sec * k / len(ws), sec * (k + 1) / len(ws)) for k, w in enumerate(ws)]
        return res


@pytest.fixture
def voiced(make_ctx, monkeypatch):
    def go(seconds, **kw):
        ctx, tts = make_ctx("voice", INPUTS, **kw), FakeTTS(seconds)

        monkeypatch.setattr(media, "get_tts", lambda cfg, log: tts)
        project(ctx).write_json(project(ctx).chunks, [[["salt stays here", "Salt stays"], ["for ever", "for ever"]]] * 3)
        return ctx, tts
    return go


async def test_voice_then_captions(voiced):
    ctx, _ = voiced(72)
    out = await media.voice(ctx)
    p = project(ctx)
    assert out["duration"] == pytest.approx(72, abs=0.1) and "rerun_from" not in out
    assert [set(x) for x in p.read_json(p.vo)] == [{"i", "dur", "text", "wav"}] * 3
    assert (await loudness(*(p.vo_dir / f"vo-{i}.wav" for i in range(3))))[0] == pytest.approx(-18, abs=1)
    assert (await media.captions(ctx))["captions"] == 6
    caps = p.read_json(p.caps)
    assert len(caps) == 3 and caps[0][0]["sub"] == "Salt stays" and len(caps[0][0]["w"]) == 2


async def test_voice_far_outside_asks_for_a_new_script_once(voiced):
    ctx, _ = voiced(130)
    out = await media.voice(ctx)
    assert out["rerun_from"] == "script" and "cut about" in out["rerun_note"]
    with pytest.raises(StepFailed, match="must last"):
        await media.voice(voiced(130, auto_reruns=1)[0])


async def test_voice_slightly_long_is_spoken_faster(voiced):
    ctx, tts = voiced(94)
    out = await media.voice(ctx)
    assert "rerun_from" not in out and out["duration"] <= 90 and len(tts.rates) == 2 and int(tts.rates[1][:-1]) > 8


def test_change_rate():
    assert media.change_rate("+8%", 1.0) == "+8%" and media.change_rate("+0%", 0.95) == "-5%"


def jpeg(w=1600, h=1000):
    b = io.BytesIO()
    Image.new("RGB", (w, h), "teal").save(b, "JPEG")
    return b.getvalue()


@pytest.fixture
def web(monkeypatch):
    """A photo web where every search finds two photos."""
    def handler(req):
        if req.url.host == "photos.test":
            return httpx.Response(200, content=jpeg(), headers={"content-type": "image/jpeg"})
        return httpx.Response(500)

    async def search(http, query, n=6):
        return [stock.Photo("T", query, f"https://photos.test/t{k}", [f"https://photos.test/{k}"], "Ann / CC BY 4.0") for k in (0, 1)], []
    monkeypatch.setattr(stock, "client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(stock, "search", search)


async def test_visuals_uses_the_pictures_the_agent_chose(make_ctx, agent, web):
    agent.answers = [{"picks": [{"scene": 2, "choice": 1, "focus_x": 0.8}, {"scene": 3, "choice": 0},
                                {"scene": 4, "choice": None, "better_query": "sea"}, {"scene": 5, "choice": None}, {"scene": 6, "choice": 9}]},
                     {"picks": [{"scene": 2, "choice": 1, "focus_x": 0.8}, {"scene": 3, "choice": 0},
                                {"scene": 4, "choice": None, "better_query": "sea"}, {"scene": 5, "choice": None}, {"scene": 6, "choice": None}]},
                     {"picks": [{"scene": 4, "choice": 0}]}]
    ctx = make_ctx("visuals", {**INPUTS, "storyboard": PHOTOS})
    out = await media.visuals(ctx)
    assert out == {"images": 3, "drawings": 0, "fallbacks": 2, "credits": ["Ann / CC BY 4.0"]}
    p = project(ctx)
    scenes = p.read_json(p.scenes)
    assert scenes[2]["data"]["image"] == "s02.jpg" and scenes[2]["data"]["credit"] == "Photo: Ann / CC BY 4.0"
    assert scenes[3]["bg"] == "s03.jpg" and "bg" not in scenes[5]
    assert scenes[6]["template"] == "fact_card" and scenes[6]["data"]["title"] == "Salt stays"
    assert scenes[-1]["data"]["handle"] == "@why.daily"
    assert not any({"image_query", "plan_b"} & set(s) for s in scenes) and len(agent.calls) == 3


async def test_visuals_without_any_source_still_makes_a_video(make_ctx, agent):
    cfg = AppConfig()
    cfg.video.visual_sources = "none"
    ctx = make_ctx("visuals", {**INPUTS, "storyboard": PHOTOS}, cfg)
    await media.visuals(ctx)
    p = project(ctx)
    assert not agent.calls and all(s["template"] != "image_caption" for s in p.read_json(p.scenes))


def test_picture_keeps_the_subject_in_the_middle(tmp_path):
    im = Image.new("RGB", (2000, 1000), "black")
    im.paste("white", (1500, 0, 1700, 1000))
    b = io.BytesIO()
    im.save(b, "PNG")
    w, h = picture.save_for_kit(b.getvalue(), tmp_path / "x.jpg", 0.8)
    assert w == 800 and h == 1000
    assert Image.open(tmp_path / "x.jpg").getpixel((w // 2, 500))[0] > 200
    with pytest.raises(ValueError, match="too small"):
        picture.save_for_kit(jpeg(500, 500), tmp_path / "y.jpg")


async def test_openverse_is_left_alone_after_a_429(monkeypatch):
    calls = []

    def handler(req):
        calls.append(req.url.host)
        return httpx.Response(429, headers={"retry-after": "3600"}) if "openverse" in req.url.host else httpx.Response(200, json={})
    monkeypatch.setattr(stock, "OPENVERSE", stock.Pacer(0))
    monkeypatch.setattr(stock, "COMMONS", stock.Pacer(0))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        photos, problems = await stock.search(http, "icy winter road")
    assert photos == [] and calls.count("api.openverse.org") == 1 and any("429" in p for p in problems)


async def test_commons_keeps_only_free_licences(monkeypatch):
    def page(k, lic):
        return {"index": k, "title": f"File:{k}", "imageinfo": [{"mime": "image/jpeg", "size": 10, "url": f"u{k}", "thumburl": f"t{k}",
                "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": "<a href='x'>Ann &amp; Bo</a>"}}}]}
    lics = ["CC BY-SA 4.0", "CC BY 4.0", "CC0", "CC BY-NC 2.0", "Public domain"]
    data = {"query": {"pages": {str(k): page(k, lic) for k, lic in enumerate(lics)}}}
    monkeypatch.setattr(stock, "COMMONS", stock.Pacer(0))
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=data))) as http:
        got = await stock.commons(http, "x", 6)
    assert [p.credit for p in got] == ["Ann & Bo / CC BY 4.0", "Ann & Bo / CC0", "Ann & Bo / Public domain"]


async def test_music_is_the_same_for_a_topic_and_credited(make_ctx, monkeypatch, tmp_path):
    bed = tmp_path / "bed.mp3"
    bed.write_bytes(b"x")

    async def fetch(title):
        return bed
    monkeypatch.setattr(beds, "fetch", fetch)
    a, b = [await media.music(make_ctx("music", INPUTS)) for _ in range(2)]
    assert a == b and a["track"] in beds.TRACKS and "CC BY 4.0" in a["credit"]


async def test_music_is_composed_when_the_download_fails(make_ctx, monkeypatch):
    async def fetch(title):
        raise httpx.ConnectTimeout("no route")
    monkeypatch.setattr(beds, "fetch", fetch)
    cfg = AppConfig()
    cfg.video.min_seconds, cfg.video.max_seconds = 5, 6
    ctx = make_ctx("music", INPUTS, cfg)
    assert (await media.music(ctx)) == {"track": "composed", "credit": None}
    assert (await loudness(project(ctx).music))[0] == pytest.approx(beds.BED_LUFS, abs=1.5)


async def test_a_short_rest_is_waited_out(monkeypatch):
    replies = [httpx.Response(429, headers={"retry-after": "0"}), httpx.Response(200, json={})]
    pacer = stock.Pacer(0)
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: replies.pop(0))) as http:
        with pytest.raises(httpx.HTTPStatusError):
            await pacer.get(http, "https://x.test", {})
        pacer.closed = __import__("time").monotonic() + 0.05
        assert (await pacer.get(http, "https://x.test", {})).status_code == 200


async def test_commons_photo_comes_in_a_usable_size_and_waits_when_told(monkeypatch):
    i = {"thumburl": "https://upload.wikimedia.org/a/330px-Sea.jpg", "url": "https://upload.wikimedia.org/a/Sea.jpg", "width": 6000}
    assert stock._commons_sizes(i) == ["https://upload.wikimedia.org/a/1920px-Sea.jpg", i["url"]]
    assert stock._commons_sizes({**i, "width": 1500}) == [i["url"]]
    answers = [httpx.Response(429, headers={"retry-after": "0"}), httpx.Response(200, headers={"content-type": "image/jpeg"}, content=b"x")]
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: answers.pop(0))) as http:
        assert await stock.download(http, i["url"]) == b"x"


async def test_gemini_quota_stops_after_first_429(make_ctx, monkeypatch):
    from sma.providers.visuals import gemini_image
    asked = []

    def handler(req):
        asked.append(str(req.url))
        return httpx.Response(429, json={"error": {"message": "Quota exceeded ... limit: 0"}})
    monkeypatch.setattr(gemini_image, "available", lambda: True)
    monkeypatch.setattr(stock, "client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    ctx = make_ctx("visuals", INPUTS)
    project(ctx).ensure()
    pics = {}
    await media._photos(ctx, "ai_image", {1: "ice", 2: "snow", 3: "rain"}, BOARD["scenes"], ["a", "b", "c", "d"], pics)
    assert len(asked) == 1 and pics == {}
    lines = [r["line"] for r in ctx.conn.execute("select line from step_log where step_run_id=?", (ctx.step_run_id,))]
    assert lines == ["generated pictures are not available now (Gemini quota); using stock pictures"]
