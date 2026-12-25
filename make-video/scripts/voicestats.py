"""Do do on dinh giong giua cac cau: F0 trung vi (pyin), do lech F0, spectral centroid, do to, toc do.

  ~/coding/video/make-video-pr-pro/.venv/bin/python tools/voicestats.py out/voF/vo.json [lines.json]
"""
import json, os, sys
import numpy as np, librosa

meta = json.load(open(sys.argv[1])); d = os.path.dirname(sys.argv[1])
lines = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else None
rows = []
for m in meta:
    y, sr = librosa.load(os.path.join(d, m['wav']), sr=16000)
    f0, vf, _ = librosa.pyin(y, fmin=60, fmax=300, sr=sr, frame_length=1024)
    f0 = f0[vf & ~np.isnan(f0)]
    cen = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
    rms = librosa.feature.rms(y=y)[0]; act = rms > rms.max() * .1
    syl = len(lines[m['i']].split()) if lines else 0
    rows.append((m['i'], np.median(f0), np.std(12 * np.log2(f0 / np.median(f0))), np.median(cen[act]), 20 * np.log10(np.mean(rms[act])), syl / (len(y) / sr)))
print(' i   F0med(Hz)  F0spread(st)  centroid(Hz)  level(dB)  syl/s')
for r in rows: print(f'{r[0]:2d}  {r[1]:8.1f}  {r[2]:10.2f}  {r[3]:11.0f}  {r[4]:8.1f}  {r[5]:5.2f}')
a = np.array([r[1:] for r in rows])
print(f'span F0med {12*np.log2(a[:,0].max()/a[:,0].min()):.2f} semitones · centroid {a[:,2].min():.0f}-{a[:,2].max():.0f} Hz · level {a[:,3].max()-a[:,3].min():.1f} dB')
