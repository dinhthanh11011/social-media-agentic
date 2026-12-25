"""Runs inside the voices environment (scripts/install-voices.sh), never inside the engine.

stdin:  {"engine": "kokoro"|"vieneu", "voice": str, "speed": float, "lines": [{"i": int, "text": str, "wav": path}]}
stdout: one JSON line per spoken line: {"i", "words": [[word, start, end], ...]} with seconds in that wav
"""
import json
import sys
import unicodedata

import numpy as np
import soundfile as sf
import torch

LAG = 0.07  # MMS marks a letter at its strongest moment, about this long after it starts


def kokoro(voice, speed):
    torch.jit.script = lambda f=None, *a, **k: f  # gone from torch 2.16, still used by a package nobody calls
    from mlx_audio.tts.utils import load_model
    model = load_model("mlx-community/Kokoro-82M-bf16")

    def say(text):
        parts = [np.array(r.audio).reshape(-1) for r in model.generate(text=text, voice=voice, speed=speed, lang_code=voice[0])]
        return np.concatenate(parts), 24000
    return say


def vieneu(voice, speed):
    from vieneu import Vieneu
    model = Vieneu()
    return lambda text: (np.asarray(model.infer(text=text, voice=voice), dtype=np.float32).reshape(-1), 48000)


def roman(word):
    w = unicodedata.normalize("NFD", word.lower().replace("đ", "d"))
    return "".join(c for c in w if "a" <= c <= "z")


class Aligner:
    def __init__(self):
        import torchaudio
        self.ta, self.bundle = torchaudio, torchaudio.pipelines.MMS_FA
        self.model, self.ids = self.bundle.get_model(with_star=False), self.bundle.get_dict(star=None)

    def __call__(self, audio, rate, text):
        words = [w for w in text.split() if roman(w)]
        x = self.ta.functional.resample(torch.from_numpy(audio.astype("float32")).unsqueeze(0), rate, self.bundle.sample_rate)
        with torch.inference_mode():
            em, _ = self.model(x)
        tokens = [[self.ids[c] for c in roman(w)] for w in words]
        ali, score = self.ta.functional.forced_align(em, torch.tensor([sum(tokens, [])], dtype=torch.int32), blank=0)
        spans = self.ta.functional.merge_tokens(ali[0], score[0].exp())
        sec, out, k = x.size(1) / em.size(1) / self.bundle.sample_rate, [], 0
        for w, t in zip(words, tokens):
            a, b = spans[k], spans[k + len(t) - 1]
            out.append([w, max(0.0, a.start * sec - LAG), b.end * sec])
            k += len(t)
        return out


def main():
    job = json.load(sys.stdin)
    answers = sys.stdout
    sys.stdout = sys.stderr  # the models print to stdout
    say, align = {"kokoro": kokoro, "vieneu": vieneu}[job["engine"]](job["voice"], job["speed"]), Aligner()
    for line in job["lines"]:
        audio, rate = say(line["text"])
        sf.write(line["wav"], audio, rate, subtype="PCM_16")
        print(json.dumps({"i": line["i"], "words": align(audio, rate, line["text"])}, ensure_ascii=False), file=answers, flush=True)


if __name__ == "__main__":
    main()
