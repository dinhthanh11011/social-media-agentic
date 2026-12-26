#!/bin/bash
# Installs the voices that run on this Mac (about 1.7 GB of packages and 3 GB of models). Safe to run again.
#   scripts/install-voices.sh            both languages
#   scripts/install-voices.sh en         only Kokoro (English)
#   scripts/install-voices.sh vi         only VieNeu (Vietnamese)
set -euo pipefail
DIR="${SMA_VOICES:-$HOME/Library/Application Support/SocialAgentic/voices}"
LANGS="${*:-en vi}"
export PATH="$HOME/.cargo/bin:/opt/homebrew/bin:$PATH"
[ -x "$DIR/bin/python" ] || uv venv -q --python 3.12 "$DIR"
pip() { uv pip install -q --python "$DIR/bin/python" --prerelease=if-necessary-or-explicit "$@"; }
get() { "$DIR/bin/python" -I - "$@"; }

pip torch==2.16.0 torchaudio==2.11.1 soundfile==0.14.0 numpy
echo "word aligner…"
get <<'P'
import torchaudio
torchaudio.pipelines.MMS_FA.get_model(with_star=False)
P
for lang in $LANGS; do case "$lang" in
  en) echo "Kokoro (English)…"
      pip mlx-audio==0.6.13 "misaki[en]==0.9.4" num2words pip
      pip "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
      get <<'P'
from huggingface_hub import snapshot_download
snapshot_download("mlx-community/Kokoro-82M-bf16")
P
      touch "$DIR/ready-kokoro" ;;
  vi) echo "VieNeu (Vietnamese)…"
      pip vieneu==3.9.1
      get <<'P'
from vieneu import Vieneu
Vieneu().infer(text="Xin chào.", voice="Hải Đăng")
P
      touch "$DIR/ready-vieneu" ;;
  *) echo "unknown language $lang (en, vi)"; exit 2 ;;
esac; done
echo "Voices are ready in $DIR"
