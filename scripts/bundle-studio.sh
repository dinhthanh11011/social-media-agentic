#!/bin/bash
# Build Studio (release) and wrap it into build/Studio.app with an ad-hoc signature.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/apps/studio"
swift build -c release 2>&1 | grep -E "error|warning: unre|Compiling|Build complete" | tail -3
BIN="$(swift build -c release --show-bin-path)"
APP="$ROOT/build/Studio.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN/Studio" "$APP/Contents/MacOS/Studio"
find "$BIN" -maxdepth 1 -name "*.bundle" -exec cp -R {} "$APP/Contents/Resources/" \;
cat > "$APP/Contents/Info.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>com.socialagentic.studio</string>
  <key>CFBundleName</key><string>Studio</string>
  <key>CFBundleDisplayName</key><string>Social Agentic Studio</string>
  <key>CFBundleExecutable</key><string>Studio</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>15.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>CFBundleURLTypes</key><array><dict>
    <key>CFBundleURLName</key><string>com.socialagentic.studio</string>
    <key>CFBundleURLSchemes</key><array><string>socialagentic</string></array>
  </dict></array>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
PL
codesign --force --deep -s - "$APP" >/dev/null 2>&1
echo "built $APP"
