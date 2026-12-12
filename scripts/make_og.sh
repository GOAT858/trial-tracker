#!/bin/sh
# Render docs/og.html to docs/og.png (1200x630 social card) with headless Chrome.
set -e
cd "$(dirname "$0")/../docs"
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --allow-file-access-from-files \
  --virtual-time-budget=4000 --window-size=1200,630 \
  --screenshot="$PWD/og.png" "file://$PWD/og.html"
