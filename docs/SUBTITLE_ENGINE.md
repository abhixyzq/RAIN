# Subtitle Engine (`rain.voice.subtitle_engine`)

- Exports `SRT`, `VTT`, `ASS`, and `JSON` with UTF-8 encoding for Hindi Devanagari + English text.
- `validate_subtitles` detects overlapping timestamps, high CPS reading speed, empty cues, and long lines.
- `burn_subtitles_ffmpeg` burns subtitles into video via FFmpeg (`ad_beat_synced_22s_1080p.mp4` verified).
