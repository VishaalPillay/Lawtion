#!/usr/bin/env bash
# Render the app icons from their SVG sources in public/icons:
#   icon.svg           rounded tile: browser tab, icon-192.png, icon-512.png
#   icon-maskable.svg  full bleed: icon-maskable-512.png, apple-touch-icon.png
# Needs Google Chrome (headless, for an exact SVG render) and ImageMagick. macOS paths.
# Run from web/: ./scripts/render-icons.sh
set -euo pipefail
cd "$(dirname "$0")/../public/icons"

CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# Headless Chrome has a minimum window size, so render at 512 and scale down.
render() {
  "$CHROME" --headless=new --disable-gpu --hide-scrollbars --default-background-color=00000000 \
    --user-data-dir="$TMP/profile" --window-size=512,512 --screenshot="$TMP/$2" \
    "file://$PWD/$1" >/dev/null 2>&1
}
# Full-bleed icons become 256-colour palette PNGs with no dithering: exact colours at a third
# of the size. The rounded tiles stay full colour so their anti-aliased corners stay smooth.
shrink() {
  local opts=(-filter Lanczos -resize "$3x$3" -strip)
  if [ "${4:-}" = palette ]; then
    magick "$TMP/$1" "${opts[@]}" -dither None -colors 256 -define png:compression-level=9 "PNG8:$2"
  else
    magick "$TMP/$1" "${opts[@]}" -define png:compression-level=9 "$2"
  fi
}

render icon.svg tile.png
render icon-maskable.svg full.png
shrink tile.png icon-512.png 512
shrink tile.png icon-192.png 192
shrink full.png icon-maskable-512.png 512 palette
shrink full.png apple-touch-icon.png 180 palette
