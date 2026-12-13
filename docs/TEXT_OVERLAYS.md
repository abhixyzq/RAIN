# Text Overlays (`rain.edit.text_overlay`)

`build_drawtext_filter(TextOverlayParams)` generates sanitized FFmpeg `drawtext` filters with:

- English & Hindi/Devanagari font resolution (`resolve_system_font` probing `Nirmala.ttc`, `mangal.ttf`, `arial.ttf`, `segoeui.ttf` on Windows).
- Positioning (`top_left`, `top_center`, `center`, `bottom_center`, `lower_third`), font size, box background, and optional `enable='between(t,...)'` timing.
- Strict rejection of shell/filtergraph metacharacters (`;`, `|`, `$`, etc.) via `sanitize_filter_param`.
