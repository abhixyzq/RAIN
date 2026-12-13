# RAIN — Media Engine

## 1. Media Scanner (`rain.media.scanner`)
Uses `ffprobe` (`-show_format -show_streams -print_format json`) with bounded parallelism (`ThreadPoolExecutor`) to inspect video, audio, image, and subtitle files.
- Extracts codec, resolution, `r_frame_rate`, `avg_frame_rate`, VFR detection, SAR/DAR, bitrate, pixel format, color space/transfer/primaries, HDR detection (`smpte2084` / `arib-std-b67` / `bt2020`), rotation metadata, audio channels, and sample rate.
- Safely classifies `corrupted`, `empty`, `unsupported`, and `missing` files, and handles Unicode filenames, spaces, and Windows paths without modifying source media.

## 2. Thumbnails & Waveforms (`rain.media.thumbnails`, `rain.media.waveform`)
- **Thumbnails:** Single-frame PNG extraction at specified timestamps and tiled `CxR` contact sheets, cached by source fingerprint.
- **Waveforms:** Decodes audio to `pcm_f32le` via FFmpeg pipe to compute multi-channel peak buckets, `peak_dbfs`, `rms_dbfs`, and `silencedetect` intervals.
