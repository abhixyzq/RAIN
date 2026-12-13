# Kinetic Typography & Multilingual Rendering (`rain.motion.typography`)

- Supports `fade`, `slide_up`, `scale_pop`, `typewriter`, and `word_by_word` reveals.
- `split_grapheme_clusters` preserves Devanagari Virama (`\u094d`) conjuncts (e.g. `प्रगति`) during typewriter animation.
- **HarfBuzz Honesty Note:** `PIL.features.check("raqm")` is `false` on the current host, so Pillow renders Devanagari glyphs via FreeType (`Nirmala.ttc`); full HarfBuzz shaping in Pillow is `PARTIAL` until `libraqm` is installed.
