#!/bin/bash
# Legend Code for Mac - installer. Nothing else needed (Python is inside the app).
set -e
APP="Legend Code.app"; DEST="$HOME/Applications"; mkdir -p "$DEST"
TMP=$(mktemp -d)
echo "==> Downloading Legend Code..."
curl -fL --progress-bar -o "$TMP/lc.zip" "https://github.com/MATRIX5578/legend-code/releases/latest/download/Legend-Code-Mac.zip"
ditto -x -k "$TMP/lc.zip" "$TMP"
rm -rf "$DEST/$APP"; ditto "$TMP/Legend-Code-Mac/$APP" "$DEST/$APP"
xattr -cr "$DEST/$APP" 2>/dev/null || true
rm -rf "$TMP"
echo "✅ Installed: $DEST/$APP"
open "$DEST/$APP"
