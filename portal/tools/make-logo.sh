#!/usr/bin/env bash
# Regenerate the ASCII WireGuard logo in the portal's wgfetch pane.
#
#   ./portal/tools/make-logo.sh [COLS] [GAMMA]     # defaults: 56 0.8
#
# COLS: logo width in characters. GAMMA: < 1 makes the red circle denser, > 1 sparser.
# Needs: curl, rsvg-convert, ImageMagick (magick), uv, bun, and a checkout of
# the asciify repo (set ASCIIFY, default ~/projects/asciify).
# Prints the logo, then writes it into templates/index.html between {% raw %} tags.
set -euo pipefail
cd "$(dirname "$0")"

COLS="${1:-56}"
GAMMA="${2:-0.8}"
LINE_HEIGHT=1.1   # must match .logo line-height in static/style.css

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

curl -fsSL -o "$WORK/wireguard.svg" https://www.wireguard.com/img/wireguard.svg
# The SVG is logo + wordmark; crop to the circular mark on the left.
sed 's|viewBox="0 0 1874.5 333.14"|viewBox="-6 -6 339 345"|' "$WORK/wireguard.svg" > "$WORK/mark.svg"
rsvg-convert -w 1200 -h 1221 -b white "$WORK/mark.svg" -o "$WORK/mark.png"
uv run --no-project --with pillow python -I fill-logo.py "$WORK/mark.png" "$WORK/filled.png"
bun render-logo.ts "$WORK/filled.png" "$COLS" "$LINE_HEIGHT" "$GAMMA" "$WORK/logo.html"

python3 - "$WORK/logo.html" ../templates/index.html <<'PY'
import sys
logo = open(sys.argv[1]).read().rstrip("\n")
path = sys.argv[2]
s = open(path).read()
start = s.index('<pre class="logo" aria-hidden="true">')
end = s.index("</pre>", start) + len("</pre>")
s = s[:start] + '<pre class="logo" aria-hidden="true">' + logo + "</pre>" + s[end:]
open(path, "w").write(s)
print(f"Updated {path}")
PY
