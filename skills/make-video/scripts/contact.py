"""Contact sheet of stills (or of frames pulled from a finished video), to review many scenes in one image.

  python3 contact.py sheet.png out/guide-2.png out/guide-9.png …          stills, 2 per row
  python3 contact.py sheet.png --video guide.mp4 4 12.3 27.9 41            frames at those seconds
"""
import subprocess, sys, tempfile, os
from PIL import Image

out, rest = sys.argv[1], sys.argv[2:]
if rest and rest[0] == '--video':
    video, ts, tmp = rest[1], rest[2:], tempfile.mkdtemp()
    rest = []
    for t in ts:
        f = os.path.join(tmp, f'{t}.png')
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', t, '-i', video, '-frames:v', '1', f], check=True)
        rest.append(f)
ims = [Image.open(f).convert('RGB') for f in rest]
w, h = 800, int(800 * ims[0].height / ims[0].width)
sheet = Image.new('RGB', (2 * w, h * ((len(ims) + 1) // 2)), 'white')
for i, im in enumerate(ims): sheet.paste(im.resize((w, h)), ((i % 2) * w, (i // 2) * h))
sheet.save(out); print(out, sheet.size)
