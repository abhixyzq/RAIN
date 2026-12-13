# Keyframe Engine (`rain.edit.keyframes`)

Supports `linear`, `step`, `ease_in`, `ease_out`, `ease_in_out`, and `bezier` (cubic Hermite) interpolation on `Effect.keyframes`:

- `add_keyframe`, `remove_keyframe`, `update_keyframe`
- `evaluate_keyframes(keyframes, parameter, time_sec)`
- `copy_keyframes`, `reverse_keyframes`
- `to_ffmpeg_piecewise_expr(keyframes, parameter)`: generates FFmpeg `between(t,...)` piecewise expressions for animated filter parameters (e.g., `keyframed_zoom`, `keyframed_opacity`).
