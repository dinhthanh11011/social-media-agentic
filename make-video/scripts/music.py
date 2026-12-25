"""Royalty-free background music from Incompetech (Kevin MacLeod, CC BY 4.0: credit it in the video and its page).

  python3 music.py search [--feel Calming,Bright] [--min 120] [--bpm 90-130]   list matching tracks
  python3 music.py get "Inspired" out/                                         download -> out/<slug>.mp3, print its credit
  python3 music.py envelope out/inspired.mp3                                   loudness per second, to pick a steady part

Good tutorial beds: Inspired (bright, 120 bpm), Wallpaper (92), Carefree (96), Life of Riley (102), Daily Beetle (100).
Pixabay is behind Cloudflare (403) and archive.org / Jamendo are mostly CC BY-NC-ND (no edits): don't use them.
"""
import json, os, subprocess, sys, urllib.parse, urllib.request

CAT = 'https://incompetech.com/music/royalty-free/pieces.json'
MP3 = 'https://incompetech.com/music/royalty-free/mp3-royaltyfree/'


def catalog():
    return json.load(urllib.request.urlopen(CAT, timeout=30))


def secs(l):
    try: h, m, s = (int(x) for x in l.split(':')); return h * 3600 + m * 60 + s
    except Exception: return 0


def credit(title):
    return f'Music: “{title}” by Kevin MacLeod (incompetech.com), licensed under CC BY 4.0 (creativecommons.org/licenses/by/4.0/)'


cmd = sys.argv[1] if len(sys.argv) > 1 else 'search'
if cmd == 'search':
    a = sys.argv[2:]
    get = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    feels = [f.strip().lower() for f in (get('--feel') or '').split(',') if f.strip()]
    mn = int(get('--min', 0)); lo, hi = (int(x) for x in get('--bpm', '0-999').split('-'))
    for p in catalog():
        feel = (p.get('feel') or '').lower()
        bpm = int(p['bpm']) if str(p.get('bpm') or '').isdigit() else 0
        if all(f in feel for f in feels) and secs(p.get('length') or '0:0:0') >= mn and (lo == 0 or lo <= bpm <= hi):
            print(f"{p['title']:32s} {p.get('length')}  {bpm or '-':>4} bpm  {p.get('feel')}")
elif cmd == 'get':
    title, out = sys.argv[2], sys.argv[3]
    p = next((p for p in catalog() if p['title'].lower() == title.lower()), None)
    if not p: sys.exit(f'no track "{title}" (try: music.py search)')
    os.makedirs(out, exist_ok=True)
    dst = os.path.join(out, 'music-' + ''.join(c if c.isalnum() else '-' for c in p['title'].lower()).strip('-') + '.mp3')
    # quote the filename in the path; a query string (curl -G --data-urlencode) gives 404
    open(dst, 'wb').write(urllib.request.urlopen(MP3 + urllib.parse.quote(p['filename']), timeout=120).read())
    print(dst); print(credit(p['title']))
elif cmd == 'envelope':
    import numpy as np
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', sys.argv[2], '-ac', '1', '-ar', '8000', '-f', 's16le', '-'], capture_output=True).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(float)
    r = [np.sqrt((a[i * 8000:(i + 1) * 8000] ** 2).mean()) for i in range(len(a) // 8000)]
    m = max(r) or 1; bars = '▁▂▃▄▅▆▇█'; s = ''.join(bars[min(7, int(x / m * 8))] for x in r)
    for i in range(0, len(s), 60): print(f'{i:4d}s', s[i:i + 60])
else:
    sys.exit(__doc__)
