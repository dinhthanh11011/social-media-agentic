"""Phase 2 voice spike (kept for reference): edge-tts voices and how well their word times match MMS_FA.

  .venv/bin/python scripts/spike_voice.py <out-dir>        needs `uv sync --extra align`
"""
import asyncio
import json
import subprocess
import sys
import unicodedata
from pathlib import Path

import edge_tts
import soundfile as sf
import torch
import torchaudio
import torchaudio.functional as F

LINES = {
    "en": ["Why is the ocean salty, when every river that feeds it tastes fresh?",
           "Rain slowly dissolves rock, and carries tiny amounts of salt down to the sea.",
           "The water evaporates. The salt stays behind, for billions of years."],
    "vi": ["Vì sao nước biển lại mặn, trong khi nước sông thì ngọt?",
           "Mưa hòa tan đá từng chút một, rồi mang muối khoáng ra biển.",
           "Nước bốc hơi đi. Còn muối thì ở lại, suốt hàng tỷ năm."],
}
VOICES = {"en": ["en-US-AndrewNeural", "en-US-AvaNeural", "en-US-BrianNeural"],
          "vi": ["vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural"]}
RATES = ["+0%", "+8%", "+15%"]


async def say(text: str, voice: str, rate: str, mp3: Path) -> list[tuple[str, float]]:
    words, audio = [], b""
    async for c in edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary").stream():
        if c["type"] == "audio":
            audio += c["data"]
        elif c["type"] == "WordBoundary":
            words.append((c["text"], c["offset"] / 1e7))
    mp3.write_bytes(audio)
    return words


def roman(w: str) -> str:
    w = unicodedata.normalize("NFD", w.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in w.lower() if "a" <= c <= "z")


bundle = torchaudio.pipelines.MMS_FA
model, D = bundle.get_model(with_star=False), bundle.get_dict(star=None)


def align(wav: Path, words: list[str]) -> list[float]:
    data, sr = sf.read(wav, dtype="float32")
    x = torchaudio.functional.resample(torch.from_numpy(data).unsqueeze(0), sr, bundle.sample_rate)
    with torch.inference_mode():
        em, _ = model(x)
    tok = [[D[c] for c in roman(w)] for w in words]
    ali, sc = F.forced_align(em, torch.tensor([[t for w in tok for t in w]], dtype=torch.int32), blank=0)
    spans, out, i = F.merge_tokens(ali[0], sc[0].exp()), [], 0
    for w in tok:
        out.append(spans[i].start * x.size(1) / em.size(1) / bundle.sample_rate)
        i += len(w)
    return out


async def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for lang, voices in VOICES.items():
        for voice in voices:
            for rate in RATES:
                off, secs, n = [], 0.0, 0
                for i, text in enumerate(LINES[lang]):
                    mp3 = out / f"{voice}{rate.replace('%', '')}-{i}.mp3"
                    words = [w for w in await say(text, voice, rate, mp3) if roman(w[0])]
                    wav = mp3.with_suffix(".wav")
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-ar", "24000", "-ac", "1", wav], check=True)
                    off += [a - e for (_, e), a in zip(words, align(wav, [w for w, _ in words]))]
                    secs += sf.info(wav).duration
                    n += len(text.split())
                mean = sum(off) / len(off)
                rows.append({"lang": lang, "voice": voice, "rate": rate, "words_per_s": round(n / secs, 2),
                             "mean_abs_ms": round(1000 * sum(map(abs, off)) / len(off)), "bias_ms": round(1000 * mean),
                             "max_ms": round(1000 * max(map(abs, off))), "boundaries": len(off), "words": n})
                print(json.dumps(rows[-1]), flush=True)
    (out / "result.json").write_text(json.dumps(rows, indent=1))


asyncio.run(main(Path(sys.argv[1])))
