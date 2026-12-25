"""Do 'co phai cung mot nguoi noi' giua cac cau: speaker embedding (Resemblyzer GE2E), cosine moi cap.

  tools/.venv/bin/python tools/speakersim.py out/vo.json [out2/vo.json ...]
In: min / trung binh cosine voi tam giong (centroid) va cap ke nhau thap nhat. Cung mot nguoi thuong >= 0,85 voi tam;
cau nao lech ra la cau nghe 'khac giong'.
"""
import json, os, sys
import numpy as np
from resemblyzer import VoiceEncoder, preprocess_wav

enc = VoiceEncoder(verbose=False)
for vj in sys.argv[1:]:
    meta = json.load(open(vj)); d = os.path.dirname(vj)
    E = np.array([enc.embed_utterance(preprocess_wav(os.path.join(d, m['wav']))) for m in meta])
    c = E.mean(0); c /= np.linalg.norm(c)
    to_c = E @ c; adj = [float(E[k] @ E[k + 1]) for k in range(len(E) - 1)]
    print(f'{vj}: vs centroid min {to_c.min():.3f} mean {to_c.mean():.3f} · adjacent min {min(adj):.3f} mean {np.mean(adj):.3f}')
    print('   per line:', ' '.join(f"{m['i']}:{s:.2f}" for m, s in zip(meta, to_c)))
