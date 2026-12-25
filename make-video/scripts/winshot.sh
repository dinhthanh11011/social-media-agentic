#!/bin/zsh
# Screenshot one window of a running macOS app as a design reference — no activation, no focus change.
#   winshot.sh "Claude" ref.png        (largest on-screen window of that app)
#   winshot.sh --list                  (owner, id, size of every normal window)
# Needs Screen Recording permission for the terminal (check: a screencapture -x shows real windows, not wallpaper).
set -e
SWIFT=$(mktemp -t winlist).swift
cat > $SWIFT <<'SW'
import CoreGraphics
let l = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as! [[String: Any]]
for w in l where (w["kCGWindowLayer"] as? Int) == 0 {
  let b = w["kCGWindowBounds"] as! [String: Any]
  print("\(w["kCGWindowOwnerName"] ?? "")\t\(w["kCGWindowNumber"]!)\t\(Int(b["Width"] as! Double))x\(Int(b["Height"] as! Double))")
}
SW
if [[ "$1" == "--list" ]]; then swift $SWIFT; rm -f $SWIFT; exit; fi
ID=$(swift $SWIFT | awk -F'\t' -v app="$1" '$1==app {split($3,s,"x"); print s[1]*s[2], $2}' | sort -rn | head -1 | cut -d' ' -f2)
rm -f $SWIFT
[[ -z "$ID" ]] && { echo "no on-screen window of \"$1\" (try --list)"; exit 1; }
screencapture -x -o -l "$ID" "$2" && echo "$2 (window $ID)"
