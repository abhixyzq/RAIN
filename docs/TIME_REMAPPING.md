# Time Remapping (`rain.edit.time_remap`)

- **Video:** `build_video_time_filters(speed, reverse, freeze_end_seconds)` compiles `reverse`, `setpts=PTS/<speed>`, and `tpad=stop_mode=clone:stop_duration=...` for freeze frames.
- **Audio:** `build_atempo_chain(speed)` chains FFmpeg `atempo` filters within `[0.5, 2.0]` per stage for arbitrary positive speeds, plus `areverse` when reversed.
- **Honesty Note:** Uses deterministic frame drop/duplication (`setpts`), not optical-flow/AI frame interpolation.
