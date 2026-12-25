"""Word timings for karaoke captions: forced alignment (torchaudio MMS_FA) of each chunk's `vo` text on its wav.

  ~/coding/video/make-video-pr-pro/.venv/bin/python align_caps.py chunks.json out/vo.json caps.js
chunks.json: per scene, [[vo, sub], ...] (null = no voice). Output (caps.js, or plain JSON when the name ends in .json for the fframes engine): CAPS[scene] = [{sub, a, b, w: [start of each sub word]}]
in seconds from the start of the line. Shown words are `sub`; their highlight times follow the vo words proportionally.
"""
import json, os, sys, unicodedata
import soundfile as sf, torch, torchaudio
import torchaudio.functional as F

def roman(w):   # strip Vietnamese diacritics -> a-z, as the MMS_FA dictionary wants
    w = w.replace('đ', 'd').replace('Đ', 'D')
    w = ''.join(c for c in unicodedata.normalize('NFD', w) if not unicodedata.combining(c)).lower()
    return ''.join(c for c in w if 'a' <= c <= 'z')

chunks, vo, out = json.load(open(sys.argv[1])), json.load(open(sys.argv[2])), sys.argv[3]
bundle = torchaudio.pipelines.MMS_FA
model, D = bundle.get_model(with_star=False), bundle.get_dict(star=None)
caps = [None] * len(chunks)
for m in vo:
    data, sr = sf.read(os.path.join(os.path.dirname(sys.argv[2]), m['wav']), dtype='float32', always_2d=True)
    wav = torchaudio.functional.resample(torch.from_numpy(data.T).mean(0, keepdim=True), sr, bundle.sample_rate)
    with torch.inference_mode(): em, _ = model(wav)
    words = [(k, r) for k, (v, _) in enumerate(chunks[m['i']]) for r in map(roman, v.split()) if r]
    tok = [[D[c] for c in r] for _, r in words]
    ali, sc = F.forced_align(em, torch.tensor([t for w in tok for t in w], dtype=torch.int32).unsqueeze(0), blank=0)
    spans = F.merge_tokens(ali[0], sc[0].exp())
    ratio = wav.size(1) / em.size(1) / bundle.sample_rate
    t, i = [], 0
    for w in tok: s = spans[i:i + len(w)]; i += len(w); t.append((s[0].start * ratio, s[-1].end * ratio))
    caps[m['i']] = []
    for k, (_, sub) in enumerate(chunks[m['i']]):
        ts = [x for (kk, _), x in zip(words, t) if kk == k]
        sw = sub.split()
        caps[m['i']].append({'sub': sub, 'a': round(ts[0][0], 2), 'b': round(ts[-1][1], 2),
                             'w': [round(ts[int(j * len(ts) / len(sw))][0], 2) for j in range(len(sw))]})
    print(m['i'], ' | '.join(f"{c['a']:.1f}-{c['b']:.1f}" for c in caps[m['i']]), f"(wav {m['dur']}s)")
open(out, 'w').write(json.dumps(caps, ensure_ascii=False) if out.endswith('.json')   # .json = fframes engine (src/show.rs)
                    else 'window.CAPS = ' + json.dumps(caps, ensure_ascii=False) + ';\n')
