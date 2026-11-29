#!/usr/bin/env bash
# Rebuild the trimmed fonts in src/assets/fonts (see the README there).
# Caveat (margin notes) and Federo (headings) only ever set English text, so keep printable
# ASCII plus a few typographic marks, and their kerning. Other layout features are dropped:
# for Caveat that is the contextual alternates, about two thirds of the file.
# Needs uv. Run from web/: ./scripts/subset-fonts.sh
set -euo pipefail
cd "$(dirname "$0")/.."

TEXT=' !"#$%&'"'"'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\]^_`abcdefghijklmnopqrstuvwxyz{|}~‘’“”–—…·•'

subset() {
  uvx --from 'fonttools[woff]' pyftsubset "$1" \
    --text="$TEXT" --layout-features=kern --flavor=woff2 --output-file="$2"
}

subset node_modules/@fontsource/caveat/files/caveat-latin-700-normal.woff2 \
  src/assets/fonts/caveat-700-subset.woff2
subset node_modules/@fontsource/federo/files/federo-latin-400-normal.woff2 \
  src/assets/fonts/federo-400-subset.woff2
