"""Cat ban thu mot mach thanh tung canh NHUNG giu lien mach: xu ly ca bai mot lan, cat o giua khoang lang,
cac doan ghep lai = dung ban goc (khong xen bien, khong chen khoang nghi moi giua canh).

  ~/coding/video/make-video-pr-pro/.venv/bin/python tools/split_contig.py lines.json take.wav out/vo [--tempo 1.12]
-> out/vo-whole.wav (da xu ly) + out/vo-<i>.wav + out/vo.json. Dung voi trang co VO_LEAD = 0, VO_PAD = 0 (do dai canh = do dai doan).
Vi sao: tach 18 file roi xen 2 dau + dat lai voi khoang nghi co dinh lam 'reset' hoi tho / do to o moi lan chuyen canh,
nghe nhu doi giong (2026-10-25: speaker embedding giua cac cau da 0,93 > hai nua cung mot cau 0,90 ma tai van nghe khac).
"""
import json, os, subprocess, sys, unicodedata
import soundfile as sf, torch, torchaudio
import torchaudio.functional as F

def roman(w):
    w = w.replace('đ', 'd').replace('Đ', 'D')
    w = ''.join(c for c in unicodedata.normalize('NFD', w) if not unicodedata.combining(c)).lower()
    return ''.join(c for c in w if 'a' <= c <= 'z')

lines, take, out = json.load(open(sys.argv[1])), sys.argv[2], sys.argv[3]
tempo = float(sys.argv[sys.argv.index('--tempo') + 1]) if '--tempo' in sys.argv else 1.0
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
whole = out + '-whole.wav'
# mot chuoi loc cho CA BAI: rut quang nghi > 0,35 s, nen nhe cho do to deu (khong chuan hoa tung cau), doi toc do
af = ('silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.15,'
      'silenceremove=stop_periods=-1:stop_duration=0.35:stop_threshold=-42dB:stop_silence=0.28,'
      'acompressor=threshold=-24dB:ratio=2:attack=15:release=250:makeup=1' + (f',atempo={tempo}' if tempo != 1 else ''))
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', take, '-af', af, '-ar', '24000', '-ac', '1', whole], check=True)

data, sr = sf.read(whole, dtype='float32'); b = torchaudio.pipelines.MMS_FA
model, D = b.get_model(with_star=False), b.get_dict(star=None)
wav = torchaudio.functional.resample(torch.from_numpy(data).unsqueeze(0), sr, b.sample_rate)
with torch.inference_mode(): em, _ = model(wav)
words = [(i, r) for i, l in enumerate(lines) if l for r in map(roman, l.split()) if r]
tok = [[D[c] for c in r] for _, r in words]
ali, sc = F.forced_align(em, torch.tensor([t for w in tok for t in w], dtype=torch.int32).unsqueeze(0), blank=0)
spans = F.merge_tokens(ali[0], sc[0].exp()); ratio = wav.size(1) / em.size(1) / b.sample_rate
t, k = [], 0
for w in tok: s = spans[k:k + len(w)]; k += len(w); t.append((s[0].start * ratio, s[-1].end * ratio))
idx = [i for i, l in enumerate(lines) if l]
first = {i: next(x for (j, _), x in zip(words, t) if j == i)[0] for i in idx}
last = {i: [x for (j, _), x in zip(words, t) if j == i][-1][1] for i in idx}
cuts = [0.0] + [(last[idx[n]] + first[idx[n + 1]]) / 2 for n in range(len(idx) - 1)] + [len(data) / sr]
meta = []
for n, i in enumerate(idx):
    a, e = round(cuts[n] * sr), round(cuts[n + 1] * sr)
    sf.write(f'{out}-{i}.wav', data[a:e], sr)
    meta.append({'i': i, 'dur': round((e - a) / sr, 4), 'text': lines[i], 'wav': f'{os.path.basename(out)}-{i}.wav'})
    print(f'{i}: {cuts[n]:.2f}-{cuts[n + 1]:.2f}s ({(e - a) / sr:.2f}s), voice {first[i] - cuts[n]:.2f}s in')
json.dump(meta, open(out + '.json', 'w'), ensure_ascii=False, indent=1)
print(f'{whole}: {len(data) / sr:.1f}s')
