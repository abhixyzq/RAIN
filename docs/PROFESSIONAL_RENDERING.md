# Professional Rendering (`rain.render.ffmpeg_backend`)

`FfmpegRenderBackend` compiles validated `Project` timelines into FFmpeg filtergraphs with:

- Intel Quick Sync (`h264_qsv`, `hevc_qsv`) hardware encoding with automatic verified fallback to `libx264` / `libx265`.
- `xfade` video transitions and `acrossfade` audio crossfades.
- Multi-track Picture-in-Picture / overlay compositing (`overlay` with opacity).
- Per-clip effect stacks (`color_correction`, `color_grade`, `lut_3d`, `keyframed_zoom`, `text_overlay`, `freeze_frame`, `fade_in`, `fade_out`, `audio_loudnorm`, `audio_pan`).
- Track mute & solo audio mixing.

## Verified 1080p Render Metrics (`renders/phase06_demo/`)

- `v1_pro_1080p.mp4`: `1920x1080`, `h264_qsv`, `fallback_used=false`, `duration=4.5s`, `render_time=3.938s`, `2,051,775` bytes.
- `v2_pro_revised_1080p.mp4`: `1920x1080`, `h264_qsv`, `fallback_used=false`, `duration=4.5s`, `render_time=6.219s`, `2,319,234` bytes.
- `v3_reverse_freeze_720p.mp4`: `1280x720`, `h264_qsv`, `fallback_used=false`, `duration=2.0s`, `render_time=0.672s`, `805,866` bytes.
