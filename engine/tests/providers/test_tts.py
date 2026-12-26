import math
import sys
import array
from datetime import datetime, timezone

import pytest
from edge_tts.exceptions import NoAudioReceived

from sma.config.schema import AppConfig
from sma.providers import tts
from sma.providers.tts import base, edge, local
from sma.providers.tts.base import RATE, WordTime, fit_words, read_wav, sound_range, write_wav
from sma.workflow.errors import RetryLater


def tone(before: float, secs: float, after: float) -> array.array:
    return array.array("h", [0] * int(before * RATE)
                       + [int(9000 * math.sin(i * 0.06)) for i in range(int(secs * RATE))] + [0] * int(after * RATE))


@pytest.fixture
def fake_edge(tmp_path, monkeypatch):
    """A "voice" of one second with half a second of silence on both sides; words are spread over it."""
    src = tmp_path / "src.wav"
    write_wav(src, tone(0.5, 1.0, 0.5))
    state = {"fail": 0, "said": []}

    class Communicate:
        def __init__(self, text, voice, *, rate, boundary, **timeouts):
            self.text = text
            state["said"].append((text, voice, rate))

        async def stream(self):
            if state["fail"]:
                state["fail"] -= 1
                raise NoAudioReceived("busy")
            yield {"type": "audio", "data": src.read_bytes()}
            words = self.text.replace(".", "").split()
            for i, w in enumerate(words):
                yield {"type": "WordBoundary", "text": w, "offset": (0.5 + i / len(words)) * 1e7, "duration": 1e7 / len(words)}
    monkeypatch.setattr(edge.edge_tts, "Communicate", Communicate)
    monkeypatch.setattr(edge, "BACKOFF", (0, 0, 0))
    return state


async def test_edge_writes_trimmed_wavs_and_words(fake_edge, tmp_path):
    res = await edge.EdgeTTS().synthesize(["Salt stays here.", None, "Rain falls."], "v", "+8%", tmp_path / "vo")
    assert [v["i"] for v in res.vo] == [0, 2] and res.vo[0]["wav"] == "vo-0.wav"
    assert res.vo[0]["dur"] == pytest.approx(base.LEAD + 1.0 + 0.08 + base.TAIL, abs=0.03)
    pcm = read_wav(tmp_path / "vo" / "vo-0.wav")
    assert len(pcm) / RATE == pytest.approx(res.vo[0]["dur"], abs=0.002)
    assert sound_range(pcm)[0] / RATE == pytest.approx(base.LEAD, abs=0.02)
    assert [w.word for w in res.words[0]] == ["Salt", "stays", "here."]
    assert res.words[0][0].start == pytest.approx(base.LEAD, abs=0.02)
    assert sorted(p.name for p in (tmp_path / "vo").iterdir()) == ["vo-0.wav", "vo-2.wav"]


async def test_transient_failure_is_retried_then_waits(fake_edge, tmp_path):
    fake_edge["fail"] = 2
    assert (await edge.EdgeTTS().synthesize(["Hi there."], "v", "+0%", tmp_path)).vo
    fake_edge["fail"] = 0
    await edge.EdgeTTS().synthesize(["Hi there."], "v", "+0%", tmp_path / "a")
    said = len(fake_edge["said"])
    await edge.EdgeTTS().synthesize(["Hi there."], "v", "+0%", tmp_path / "a")
    assert len(fake_edge["said"]) == said  # kept from the first time
    fake_edge["fail"] = 99
    with pytest.raises(RetryLater) as e:
        await edge.EdgeTTS().synthesize(["Bye now."], "v", "+0%", tmp_path)
    assert e.value.retry_at > datetime.now(timezone.utc)


def test_words_follow_the_text_when_the_engine_splits_them_differently():
    heard = [WordTime("thirty", 0.0, 0.4), WordTime("five", 0.4, 0.8), WordTime("grams", 1.0, 1.5)]
    got = fit_words("Thirty-five grams!", heard)
    assert [w.word for w in got] == ["Thirty-five", "grams!"]
    assert got[0].start == pytest.approx(0, abs=1e-3) and got[0].end == pytest.approx(0.8, abs=0.01) and got[1].start == pytest.approx(1.0, abs=0.01)
    joined = fit_words("a b c d", [WordTime("ab", 0, 1), WordTime("cd", 2, 3)])
    assert [round(w.start, 2) for w in joined] == [0, 0.5, 2, 2.5]


def test_silent_voice_is_an_error():
    with pytest.raises(ValueError, match="silent"):
        sound_range(array.array("h", [0] * RATE))


async def quiet(line):
    pass


class Voice:
    def __init__(self, name, error=None):
        self.name, self.error, self.calls = name, error, 0

    async def synthesize(self, lines, voice, rate, out_dir):
        self.calls += 1
        if self.error:
            raise self.error
        return base.TTSResult()


async def test_the_next_voice_steps_in_and_stays(tmp_path):
    down, up = Voice("a", RetryLater(datetime.now(timezone.utc), "busy")), Voice("b")
    v = tts.Voices([(down, "x"), (up, "y")], quiet)
    await v.synthesize(["hi"], "+0%", tmp_path)
    await v.synthesize(["hi"], "+5%", tmp_path)
    assert (v.name, v.voice, down.calls, up.calls) == ("b", "y", 1, 2)
    with pytest.raises(RetryLater):
        await tts.Voices([(down, "x")], quiet).synthesize(["hi"], "+0%", tmp_path)


def test_choice_of_voice(monkeypatch):
    cfg = AppConfig()

    def order(provider, lang):
        cfg.video.tts_provider, cfg.content.language = provider, lang
        return [t.name for t, _ in tts.get_tts(cfg, quiet).choices]
    assert order("local", "vi") == ["edge"]  # not installed
    monkeypatch.setattr(tts.local, "installed", lambda lang: True)
    assert order("auto", "vi") == order("local", "en") == ["local", "edge"]
    assert order("auto", "en") == order("edge", "vi") == ["edge", "local"]


async def test_local_voice_speaks_through_its_worker(tmp_path, monkeypatch):
    worker = tmp_path / "worker.py"
    write_wav(tmp_path / "tone.wav", tone(0.3, 2.0, 0.2))
    worker.write_text(f"""import json, shutil, sys
for l in json.load(sys.stdin)["lines"]:
    shutil.copy({str(tmp_path / 'tone.wav')!r}, l["wav"])
    print(json.dumps({{"i": l["i"], "words": [["Muối", 0.3, 1.3], ["ở", 1.3, 2.3]]}}))
""")
    monkeypatch.setattr(local, "WORKER", worker)
    monkeypatch.setattr(local, "python", lambda: sys.executable)
    res = await local.LocalTTS("vi").synthesize([None, "Muối ở."], "Minh Đức", "+25%", tmp_path / "vo")
    assert res.vo[0]["dur"] == pytest.approx(base.LEAD + 1.6 + 0.08 + base.TAIL, abs=0.05)
    assert res.words[1][1].start == pytest.approx(base.LEAD + 0.8, abs=0.04)
    assert [p.name for p in (tmp_path / "vo").iterdir()] == ["vo-1.wav"]
