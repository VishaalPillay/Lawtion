#!/usr/bin/env bash
# Render the app icons from their SVG sources in public/icons:
#   icon.svg           the bands on black, full bleed: browser tab, icon-192.png, icon-512.png
#   icon-maskable.svg  the same, the mark inside the safe zone: icon-maskable-512.png,
#                      apple-touch-icon.png
# Both are full bleed on purpose: the phone or desktop rounds the icon itself, so a tile drawn
# into the icon would sit inside the platform's own shape.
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
# The maskable icons become 256-colour palette PNGs with no dithering: exact colours at a third
# of the size. The others stay full colour.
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

# iPhone splash screens (iOS ignores the manifest's background): the full-bleed icon on the same
# black ground, so only the bands show, one per screen size. index.html links each with its
# media query.
SPLASH=../splash
mkdir -p "$SPLASH"
# css-width css-height pixel-ratio
while read -r w h r; do
  pw=$((w * r)); ph=$((h * r)); size=$((pw * 36 / 100))
  magick -size "${pw}x${ph}" xc:"#0b0b0c" \
    \( icon-maskable-512.png -filter Lanczos -resize "${size}x${size}" \) \
    -gravity center -geometry "+0-$((ph / 16))" -composite -strip \
    -dither None -colors 256 -define png:compression-level=9 "PNG8:$SPLASH/splash-${pw}x${ph}.png"
done <<'SIZES'
440 956 3
402 874 3
430 932 3
393 852 3
428 926 3
390 844 3
375 812 3
414 896 3
414 896 2
375 667 2
SIZES
