# Automated Repair (`repair_planner.py`)

**Version:** RAIN v0.12.0

## Deterministic Repair Operations

`build_repair_plan(inspection, ai_recommendations=None)` maps detected defects into typed, non-destructive `RepairOperation` items:

1. `fix_export_resolution`: Updates project `output_width` / `output_height` to match `expected_width` / `expected_height`.
2. `normalize_audio_loudness`: Increases quiet clip `volume` (bounded `<= 4.0`) and/or applies loudness gain targeting profile `target_lufs`.
3. `attenuate_audio_gain`: Reduces clip `volume` when `AUDIO_CLIPPING_RISK` (`> -0.5 dBTP`) is detected.
4. `clamp_text_to_safe_area`: Adjusts `text_overlay` parameters to stay within broadcast-safe margins.

All repairs clone/edit the timeline non-destructively and render to a new revision file; original source media is never modified.
