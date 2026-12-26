#!/bin/bash
# Starts the engine (the LaunchAgent runs this). After an approved change was merged, it counts the starts: when the engine
# fails to start three times, it puts the code back to the commit before the change. Plain bash and the system python3 only,
# so a change that breaks the engine's own code cannot break the way back. Proposals may never edit this file.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP_HOME="${SMA_HOME:-$HOME/Library/Application Support/SocialAgentic}"
MARK="$APP_HOME/upgrade.json"
UV="${UV:-$(command -v uv || echo /opt/homebrew/bin/uv)}"
if [ -f "$MARK" ]; then
  /usr/bin/python3 -I - "$MARK" "$ROOT" <<'PY'
import json, subprocess, sys
mark, root = sys.argv[1], sys.argv[2]
try:
    m = json.load(open(mark))
except ValueError:
    sys.exit(0)
if not m.get("rolled_back"):
    m["attempts"] = int(m.get("attempts", 0)) + 1
    if m["attempts"] > 3:
        head = subprocess.run(["git", "-C", root, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        if head == m.get("merged"):
            subprocess.run(["git", "-C", root, "reset", "-q", "--hard", m["base"]], check=False)
        m["rolled_back"] = True
    with open(mark, "w") as f:
        json.dump(m, f)
PY
fi
cd "$ROOT/engine" || exit 1
export SMA_BOOT=1  # tells the engine that a broken change can be rolled back
exec "$UV" run --project "$ROOT/engine" sma serve "$@"
