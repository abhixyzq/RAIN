# Quality Defect Registry (`QUALITY_DEFECT_REGISTRY.md`)

**Version:** RAIN v0.12.0

## Supported Defect Types

| Defect Type | Severity | Detection Source | Auto-Repairable |
| :--- | :--- | :--- | :--- |
| `EMPTY_OR_UNREADABLE_OUTPUT` | `CRITICAL` | File existence / size / FFprobe | No (requires re-render) |
| `RESOLUTION_MISMATCH` | `CRITICAL` | FFprobe stream width/height vs expected | Yes (`fix_export_resolution`) |
| `DURATION_MISMATCH` | `HIGH` | FFprobe duration vs `expected_duration_sec +/- tolerance` | Timeline adjustment |
| `MISSING_AUDIO` | `CRITICAL` | FFprobe audio stream check | Requires audio source |
| `LOW_AUDIO_LOUDNESS` | `HIGH` | FFmpeg `ebur128` `< -28.0 LUFS` | Yes (`normalize_audio_loudness`) |
| `AUDIO_CLIPPING_RISK` | `HIGH` | FFmpeg `ebur128` `> -0.5 dBTP` | Yes (`attenuate_audio_gain`) |
| `BLACK_FRAME` | `HIGH` | Streaming OpenCV mean luma `< 10.0` | Diagnostic / trim |
| `FROZEN_FRAMES` | `MEDIUM` | Streaming OpenCV frame delta `< 0.4` | Diagnostic |
| `SAFE_AREA_VIOLATION` | `MEDIUM` | Timeline `text_overlay` boundary check | Yes (`clamp_text_to_safe_area`) |
