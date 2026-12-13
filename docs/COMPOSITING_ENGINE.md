# Compositing Engine (`rain.edit.compositing`)

- **Aspect Ratio Presets (`ASPECT_PRESETS`):** `16:9` (`1920x1080`), `9:16` (`1080x1920`), `1:1` (`1080x1080`), `21:9` (`2560x1080`), `4:5` (`1080x1350`).
- **Framing:** `build_framing_filters(FramingSpec)` supports `fit` (letterbox/pillarbox pad) and `fill` (aspect-preserving scale + center crop).
- **Picture-in-Picture & Blend Modes:** `build_pip_overlay_filter` and `build_blend_filter` (`normal`, `multiply`, `screen`, `overlay`, `addition`, `darken`, `lighten`).
