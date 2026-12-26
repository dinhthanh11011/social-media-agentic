#!/bin/bash
# Generates the kit's sound effects with ffmpeg (no downloads, no licence): 48 kHz mono, peak -3 dBFS.
#   bash gen_sfx.sh [out-dir]      default: this folder
set -euo pipefail
OUT="${1:-$(cd "$(dirname "$0")" && pwd)}"; mkdir -p "$OUT"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

# make <name> <seconds> <lavfi graph>: render to float, measure the peak, then write it at -3 dBFS
make() {
  ffmpeg -v error -y -f lavfi -i "$3" -t "$2" -ar 48000 -ac 1 -c:a pcm_f32le "$TMP/$1.wav"
  local peak
  peak="$(ffmpeg -hide_banner -i "$TMP/$1.wav" -af astats=measure_perchannel=none -f null - 2>&1 | sed -n 's/.*Peak level dB: //p' | tail -1)"
  ffmpeg -v error -y -i "$TMP/$1.wav" -af "volume=$(awk "BEGIN{print -3 - ($peak)}")dB" -ar 48000 -ac 1 -c:a pcm_s16le "$OUT/$1.wav"
}

# pink noise, a band rising 400 -> 3000 Hz (three bands crossfaded over time), faded at both ends
make whoosh_s 0.6 "anoisesrc=color=pink:seed=7:r=48000:d=0.6,asplit=3[a][b][c];\
[a]bandpass=f=400:w=400,volume='max(0,1-t/0.3)':eval=frame[x];\
[b]bandpass=f=1200:w=900,volume='max(0,1-abs(t-0.3)/0.3)':eval=frame[y];\
[c]bandpass=f=3000:w=2000,volume='max(0,(t-0.3)/0.3)':eval=frame[z];\
[x][y][z]amix=inputs=3:normalize=0,afade=t=in:d=0.18,afade=t=out:st=0.36:d=0.24"
# 880 -> 440 Hz over 60 ms (phase = integral of the falling frequency), exponential decay
make pop_s 0.06 "aevalsrc='sin(2*PI*(880*t-440*t*t/0.12))*exp(-55*t)*min(1,t/0.001)':s=48000:d=0.06"
make click_s 0.015 "aevalsrc='(2*random(0)-1)*exp(-400*t)':s=48000:d=0.015"
# eight short clicks at irregular times over 0.8 s
E=""; for at in 0.02 0.11 0.19 0.31 0.40 0.52 0.60 0.71; do E="$E+gte(t,$at)*exp(-300*max(0,t-$at))"; done
make typing_s 0.8 "aevalsrc='(2*random(0)-1)*(${E#+})':s=48000:d=0.8"
