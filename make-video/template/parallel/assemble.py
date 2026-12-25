"""Ghep parts/sNN.html (moi agent mot nhom canh) thanh guide.html. Canh thieu -> placeholder de timeline van dung.

  python3 assemble.py [--out guide.html]
Moi part gom: <style>…</style> (chi selector #sNN…), <div id="sNN" class="scene el">…</div>, <script>SCENE_DEFS[NN] = {…};</script>
"""
import re, sys, os
N = int(os.environ.get('SCENES', 20))
out = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else 'guide.html'
styles, divs, scripts, missing = [], [], [], []
for i in range(N):
    p = f'parts/s{i:02d}.html'
    if not os.path.exists(p):
        missing.append(i); divs.append(f'<div id="s{i}" class="scene el"><div class="abs center h" style="top:600px">scene {i} missing</div></div>'); continue
    s = open(p).read()
    styles += re.findall(r'<style>(.*?)</style>', s, re.S)
    scripts += re.findall(r'<script>(.*?)</script>', s, re.S)
    body = re.sub(r'<style>.*?</style>|<script>.*?</script>', '', s, flags=re.S).strip()
    divs.append(body)
html = f'''<!doctype html>
<!-- Mercury 3 v4 — assembled by assemble.py from parts/ (scenes built by parallel subagents). Do not edit; edit parts/. -->
<html lang="vi"><head><meta charset="utf-8"><title>Mercury 3 — v4</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&family=JetBrains+Mono:wght@400;500;700&display=block" rel="stylesheet">
<link rel="stylesheet" href="base.css">
<style>{"".join(styles)}</style></head>
<body>
<div id="stage">
 <div id="cam">
  <div id="bgw"><div class="blob" id="b1"></div><div class="blob" id="b2"></div><div class="blob" id="b3"></div></div>
  <div id="grid"></div><canvas id="pc" width="900" height="1600"></canvas>
  <div id="safe">
{chr(10).join(divs)}
  </div>
 </div>
 <div id="flash"></div><div id="wipe"></div>
 <div id="kshade"></div><div id="kara"></div>
 <div id="vig"></div><div id="grain"></div>
 <div id="top"><div class="brand"><i>AI</i>AI DAILY</div><div id="chap"><b>01</b><span></span></div></div>
 <div id="prog"><b></b></div>
</div>
<script>window.STAGE_W = 900; window.STAGE_H = 1600; window.VO_LEAD = 0; window.VO_PAD = 0; window.WHOOSH_VOL = .05;</script>
<script src="caps.js"></script>
<script src="../engine.js"></script>
<script src="fx.js"></script>
<script>
const SCENE_DEFS = [];
const PUSH = [[0, [1, 450, 800]], [99, [1.045, 450, 760]]];
{chr(10).join(scripts)}
const SCENES = Array.from({{ length: {N} }}, (_, i) => SCENE_DEFS[i] || {{ min: 4, cursor: false, cam: PUSH, draw: lt => op('#s' + i, 1) }});
window.ready = document.fonts.ready.then(() => run(SCENES, '../sfx/'));
</script>
</body></html>
'''
open(out, 'w').write(html)
ids = re.findall(r'id="([^"$]+)"', html)
dup = sorted({x for x in ids if ids.count(x) > 1})
print(f'{out}: {N - len(missing)}/{N} scenes' + (f', missing {missing}' if missing else '') + (f', DUPLICATE IDS {dup}' if dup else ', ids unique'))
