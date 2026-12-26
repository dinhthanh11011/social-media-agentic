import json

import pytest

from sma.video.captions import WordTime, build_caps, split_words
from sma.video.project import VideoProject


def times(*starts, d=0.2):
    return [WordTime(f"w{i}", s, s + d) for i, s in enumerate(starts)]


def test_build_caps_one_chunk():
    caps = build_caps([[("one two three", "one two three")]], {0: times(0.1, 0.4, 0.9)})
    assert caps == [[{"sub": "one two three", "a": 0.1, "b": 1.1, "w": [0.1, 0.4, 0.9]}]]


def test_build_caps_sub_differs_from_vo():
    chunks = [[("three hundred fifty times saltier", "350× saltier"), ("than a river", "than a river")]]
    caps = build_caps(chunks, {0: times(0, .3, .6, .9, 1.2, 2, 2.2, 2.4)})[0]
    assert [len(c["w"]) for c in caps] == [2, 3]
    assert caps[0]["w"] == [0, 0.6] and caps[1]["a"] == 2
    assert all(a <= b for c in caps for a, b in zip(c["w"], c["w"][1:]))


def test_silent_scene_none():
    assert build_caps([None, [("a", "a")]], {1: times(0.5)})[0] is None


def test_vietnamese_words_preserved():
    cap = build_caps([[("Vì sao nước biển mặn", "Vì sao nước biển mặn?")]], {0: times(0, .2, .4, .6, .8)})[0][0]
    assert cap["sub"] == "Vì sao nước biển mặn?" and len(cap["w"]) == 5


def test_punctuation_alone_is_not_a_spoken_word():
    assert split_words("Salt — a lot … of it!") == ["Salt", "a", "lot", "of", "it!"]


def test_wrong_word_count_is_an_error():
    with pytest.raises(ValueError, match="scene 0"):
        build_caps([[("one two", "one two")]], {0: times(0.1)})


def test_project_layout(tmp_path):
    p = VideoProject(tmp_path / "video").ensure()
    assert p.vo_dir.is_dir() and p.images_dir.is_dir() and p.music.parent.is_dir() and p.out_dir.is_dir()
    assert {f.name for f in p.sfx_dir.iterdir()} == {"whoosh_s.wav", "pop_s.wav", "click_s.wav", "typing_s.wav"}
    p.write_json(p.scenes, [{"a": "ặ"}])
    assert json.loads(p.scenes.read_text()) == [{"a": "ặ"}] and "ặ" in p.scenes.read_text()
    assert p.video("9x16").name == "video.mp4" and p.video("16x9").name == "video-16x9.mp4"
