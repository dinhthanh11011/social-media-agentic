#!/bin/bash
# New fframes short (9:16) from template/fframes-short:
#   newff.sh <project-dir> <ai-daily|vi-sao> <scene-count>
# e.g. newff.sh ~/coding/video/glm55-guide/ff ai-daily 18
#      newff.sh ~/coding/video/vi-sao/bau-troi/ff vi-sao 15
# Creates <dir>/{Cargo.toml,src/,media/,sfx/,out/vo,out/music}, scenes s00..s(N-1) as placeholders,
# the channel's starter scenes (AI Daily: intro s00 + end card as the LAST scene; Vì sao: intro s00) and brand B.
# Never overwrites an existing directory.
set -e
SK="$(cd "$(dirname "$0")/.." && pwd)"; T="$SK/template/fframes-short"
D="$1"; CH="$2"; N="$3"
[ -n "$D" ] && [ -n "$CH" ] && [ -n "$N" ] || { echo "usage: newff.sh <dir> <ai-daily|vi-sao> <scene-count>"; exit 1; }
[ -e "$D" ] && { echo "$D exists: not overwriting"; exit 1; }
mkdir -p "$(dirname "$D")"
cp -R "$T" "$D"; rm -rf "$D/starters" "$D/frames" "$D/strip.png"
mkdir -p "$D/out/vo" "$D/out/music" "$D/sfx"
cp ~/.claude/skills/science-explainer-short/template/sfx/*.wav "$D/sfx/"
python3 - "$D" "$CH" "$N" "$T/starters" <<'PY'
import sys, re, shutil, os
d, ch, n, st = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
sc = f'{d}/src/scenes'
ph = open(f'{sc}/placeholder.rs.txt').read()
for f in os.listdir(sc):
    if re.fullmatch(r's\d\d\.rs', f): os.remove(f'{sc}/{f}')
for i in range(n): open(f'{sc}/s{i:02d}.rs', 'w').write(ph.replace('NN', f'{i:02d}'))
m = open(f'{sc}/mod.rs').read()
m = re.sub(r'scenes!\([^)]*\);', 'scenes!(' + ', '.join(f's{i:02d}' for i in range(n)) + ');', m)
m = re.sub(r'pub const COUNT: usize = \d+;', f'pub const COUNT: usize = {n};', m)
open(f'{sc}/mod.rs', 'w').write(m)
b = open(f'{d}/src/brand.rs').read()
b = re.sub(r'pub const B: Brand = \w+;', 'pub const B: Brand = ' + ('VI_SAO' if ch == 'vi-sao' else 'AI_DAILY') + ';', b)
open(f'{d}/src/brand.rs', 'w').write(b)
if ch == 'vi-sao':
    shutil.copy(f'{st}/vi-sao/s00.rs', f'{sc}/s00.rs')
else:
    shutil.copy(f'{st}/ai-daily/s00.rs', f'{sc}/s00.rs')
    shutil.copy(f'{st}/ai-daily/s17.rs', f'{sc}/s{n-1:02d}.rs')
print(f'{d}: {n} scenes, brand {ch}')
PY
echo "next: edit src/brand.rs (AI Daily: new accent colours), src/scenes/s00.rs (intro text/graphic)$( [ "$CH" = ai-daily ] && echo ", the end card's source list")"
