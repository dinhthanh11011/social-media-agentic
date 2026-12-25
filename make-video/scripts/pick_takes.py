"""Chon moi cau mot ban (tu tools/takes.py) sao cho ca bai mot tong giong, roi can chinh phan con lech.

  ~/coding/video/make-video-pr-pro/.venv/bin/python tools/pick_takes.py out/takes out/vo [--tempo 1.12] [--target-hz 135]
Muc tieu mac dinh = trung vi F0 / centroid cua moi ban hop le. Diem = |lech F0 (nua cung)| + 2*|lech centroid (octave)|.
Ban chon: bo khoang lang 2 dau, rut quang nghi > 0,3 s, dich cao do phan lech con lai (asetrate+atempo, chi khi > 0,25 nua cung),
can do to ve cung muc, roi atempo. -> out/vo-<i>.wav + out/vo.json (dung cho render.mjs --vo va align.py)
"""
import json, os, subprocess, sys, tempfile
import numpy as np, librosa, soundfile as sf

src, out = sys.argv[1], sys.argv[2]
arg = lambda n, d: type(d)(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d
tempo, target_hz = arg('--tempo', 1.0), arg('--target-hz', 0.0)
takes = json.load(open(os.path.join(src, 'takes.json')))

def feats(path):
    y, sr = librosa.load(path, sr=16000)
    f0, vf, _ = librosa.pyin(y, fmin=60, fmax=320, sr=sr, frame_length=1024); f0 = f0[vf & ~np.isnan(f0)]
    rms = librosa.feature.rms(y=y)[0]; act = rms > rms.max() * .1
    cen = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
    return dict(f0=float(np.median(f0)) if len(f0) > 20 else 0, cen=float(np.median(cen[act])), lvl=float(20 * np.log10(np.mean(rms[act]))))

for t in takes:
    t.update(feats(os.path.join(src, t['wav'])))
    t['ok'] = t['f0'] > 0 and t['dur'] >= len(t['text']) / 25 and (t['sim'] is None or t['sim'] >= .85)
ok = [t for t in takes if t['ok']]
F0 = target_hz or float(np.median([t['f0'] for t in ok])); CEN = float(np.median([t['cen'] for t in ok])); LVL = float(np.median([t['lvl'] for t in ok]))
print(f'target F0 {F0:.1f} Hz · centroid {CEN:.0f} Hz · level {LVL:.1f} dB · {len(ok)}/{len(takes)} takes usable')
st = lambda a, b: 12 * np.log2(a / b)
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True); meta = []
for i in sorted({t['i'] for t in takes}):
    cand = [t for t in takes if t['i'] == i and t['ok']] or [t for t in takes if t['i'] == i]
    for t in cand: t['score'] = abs(st(t['f0'], F0)) + 2 * abs(np.log2(t['cen'] / CEN))
    b = min(cand, key=lambda t: t['score'])
    shift = -st(b['f0'], F0) if abs(st(b['f0'], F0)) > .25 else 0
    k = 2 ** (shift / 12)
    af = ['silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.05,areverse,silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.1,areverse',
          'silenceremove=stop_periods=-1:stop_duration=0.3:stop_threshold=-42dB:stop_silence=0.22']
    if shift: af.append(f'asetrate={24000 * k:.1f},aresample=24000,atempo={1 / k:.5f}')
    af.append(f'volume={LVL - b["lvl"]:.2f}dB')
    if tempo != 1: af.append(f'atempo={tempo}')
    dst = f'{out}-{i}.wav'
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', os.path.join(src, b['wav']), '-af', ','.join(af), '-ar', '24000', dst], check=True)
    d = sf.info(dst).duration
    meta.append({'i': i, 'dur': round(d, 2), 'text': b['text'], 'wav': os.path.basename(dst), 'take': b['wav'], 'shift_st': round(shift, 2)})
    print(f"{i:2d} pick {b['wav']:9s} F0 {b['f0']:6.1f} ({st(b['f0'], F0):+.2f} st) cen {b['cen']:5.0f} · others " +
          ' '.join(f"{t['f0']:.0f}/{t['cen']:.0f}{'' if t['ok'] else '✗'}" for t in takes if t['i'] == i and t is not b) + f' -> {d:.2f}s')
json.dump(meta, open(out + '.json', 'w'), ensure_ascii=False, indent=1)
