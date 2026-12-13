# Multilingual Text Rendering (`rain.motion.typography`)

- Uses `Nirmala.ttc` / `mangal.ttf` for Hindi Devanagari and `arial.ttf` / `segoeui.ttf` for English.
- `split_grapheme_clusters` preserves Devanagari Virama (`\u094d`) conjuncts.
- **HarfBuzz Note:** `PIL.features.check("raqm")` is `false` on the current host; full HarfBuzz shaping in Pillow is `PARTIAL`.
