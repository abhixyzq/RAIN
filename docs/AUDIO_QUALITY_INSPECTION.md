# Audio Quality Inspection (`audio_quality.py`)

**Version:** RAIN v0.12.0

## 1. Measurements

`inspect_audio_quality(media_path, runner=...)` executes FFmpeg `ebur128` and `astats` locally (`shell=False`):

- **Integrated Loudness (`LUFS`):** Parsed from FFmpeg `ebur128` `I:` summary line.
- **True Peak (`dBTP`):** Parsed from `Peak:` summary line.
- **Loudness Range (`LRA`):** Parsed from `LRA:` summary line.
- **RMS / Peak Level:** Fallback/cross-check via `astats`.

## 2. Defect Thresholds

- `MISSING_AUDIO`: Audio stream absent when `require_audio=True`.
- `LOW_AUDIO_LOUDNESS`: Integrated loudness `< -28.0 LUFS` (severity `HIGH`).
- `AUDIO_CLIPPING_RISK`: True peak `> -0.5 dBTP` (severity `HIGH`).
