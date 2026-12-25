# python3 ff_timeline.py [project-dir]  (fframes short): out/caps.json + out/vo/vo.json -> timeline.txt for scene agents.
# Word indexes j are what `w(scene, chunk, j)` takes in Rust. Scenes without voice (end card) get 5 s.
import json, sys, os
d = sys.argv[1] if len(sys.argv) > 1 else '.'
caps = json.load(open(os.path.join(d, 'out/caps.json')))
vo = {v['i']: v['dur'] for v in json.load(open(os.path.join(d, 'out/vo/vo.json')))}
n = max(len(caps), max(vo) + 1)
extra = int(sys.argv[2]) if len(sys.argv) > 2 else 1   # silent scenes after the last voiced one (end card)
out = ['# Timeline (seconds). Scene length = its voice segment; silent scenes (end card) = 5 s.',
       '# In Rust: w(i, k, j) = scene-local time of word j of chunk k; at(i, k, None) = start of chunk k.', '']
t = 0.0
for i in range(n + extra):
    L = vo.get(i, 5.0)
    out.append(f'scene {i:2d}: {t:8.2f} -> {t + L:8.2f}  (len {L:.2f})')
    for k, c in enumerate((caps[i] if i < len(caps) else None) or []):
        out.append(f'   chunk {k}: {c["a"]:.2f}-{c["b"]:.2f}  sub="{c["sub"]}"')
        out.append('            words: ' + ' '.join(f'{j}:{w}' for j, w in enumerate(c['sub'].split())))
    t += L
open(os.path.join(d, 'timeline.txt'), 'w').write('\n'.join(out) + '\n')
print('total', round(t, 2), 's ->', os.path.join(d, 'timeline.txt'))
