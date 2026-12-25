"""Karaoke captions: spoken word times -> the `caps.json` that scene-kit draws."""
from dataclasses import dataclass

# Per scene, [(spoken text, shown text)]; None = a scene without voice.
Chunks = list[list[tuple[str, str]] | None]


@dataclass
class WordTime:
    word: str
    start: float
    end: float


def split_words(text: str) -> list[str]:
    """The words of a text that are actually spoken (a dash or an ellipsis on its own is not)."""
    return [w for w in text.split() if any(c.isalnum() for c in w)]


def build_caps(chunks: Chunks, words: dict[int, list[WordTime]]) -> list[list[dict] | None]:
    """`words[i]` holds one entry per spoken word of scene i, in seconds from the start of that scene's voice."""
    out: list[list[dict] | None] = []
    for i, scene in enumerate(chunks):
        if not scene:
            out.append(None)
            continue
        counts = [len(split_words(vo)) for vo, _ in scene]
        got = words.get(i, [])
        if len(got) != sum(counts):
            raise ValueError(f"scene {i}: {len(got)} word times for {sum(counts)} spoken words")
        caps, at = [], 0
        for (_, sub), n in zip(scene, counts):
            ws = got[at:at + n]
            at += n
            if not ws:
                continue
            shown = sub.split()
            caps.append({"sub": " ".join(shown), "a": round(ws[0].start, 3), "b": round(ws[-1].end, 3),
                         "w": [round(ws[int(j * n / len(shown))].start, 3) for j in range(len(shown))]})
        out.append(caps)
    return out
