#!/bin/bash
# Idempotent toolchain setup for Social Media Agentic (macOS).
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="$HOME/.cargo/bin:/opt/homebrew/bin:$PATH"
declare -a ROWS=()
row() { ROWS+=("$1|$2"); }

if ! xcode-select -p >/dev/null 2>&1; then xcode-select --install || true; fi
xcode-select -p >/dev/null 2>&1 && row "Xcode CLT" "✔" || row "Xcode CLT" "✘ (run xcode-select --install)"

if ! command -v brew >/dev/null; then row "Homebrew" "✘ (install from https://brew.sh)"; else row "Homebrew" "✔"; fi
command -v uv >/dev/null || brew install uv
command -v uv >/dev/null && row "uv" "✔ $(uv --version | cut -d' ' -f2)" || row "uv" "✘"
command -v ffmpeg >/dev/null || brew install ffmpeg
command -v ffmpeg >/dev/null && row "ffmpeg" "✔" || row "ffmpeg" "✘"
if ! command -v cargo >/dev/null; then curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain stable >/dev/null; fi
command -v cargo >/dev/null && row "rust" "✔ $(rustc --version | cut -d' ' -f2)" || row "rust" "✘"
command -v claude >/dev/null && row "claude CLI" "✔" || row "claude CLI" "✘ (install Claude Code and log in)"
(cd "$ROOT/engine" && uv sync -q) && row "engine deps" "✔" || row "engine deps" "✘"
V="$HOME/Library/Application Support/SocialAgentic/voices"
{ [ -f "$V/ready-kokoro" ] || [ -f "$V/ready-vieneu" ]; } && row "local voices" "✔" || row "local voices" "– (optional, about 5 GB: scripts/install-voices.sh)"

printf '\n%-14s %s\n' "component" "status"
for r in "${ROWS[@]}"; do printf '%-14s %s\n' "${r%%|*}" "${r#*|}"; done
