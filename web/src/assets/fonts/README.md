# Trimmed fonts

Two fonts are cut down to what LAWTION sets in them, to keep the offline precache small.
Both keep printable ASCII, curly quotes, dashes, the ellipsis, the middle dot and the bullet,
plus kerning, and drop every other script and layout feature.

| File                      | Source                     | Used for                               | Size           |
| ------------------------- | -------------------------- | -------------------------------------- | -------------- |
| `federo-400-subset.woff2` | `@fontsource/federo` 5.3.0 | Headings (`font-display`)              | 26.6 → 16.4 KB |
| `caveat-700-subset.woff2` | `@fontsource/caveat` 5.3.0 | Handwritten margin notes (`font-hand`) | 51.0 → 17.0 KB |

Caveat also loses its contextual alternates, so each letter keeps one form.

Rebuild with `./scripts/subset-fonts.sh` (needs uv). Both fonts are under the SIL Open Font
License 1.1 (`Federo-OFL.txt`, `Caveat-OFL.txt`). A character outside the subset falls back
to the next font in the stack.
