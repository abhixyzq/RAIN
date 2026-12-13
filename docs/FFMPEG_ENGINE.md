# RAIN — FFmpeg Execution Engine

`rain.media.ffmpeg.FfmpegRunner` provides a secure, structured wrapper around `ffmpeg` and `ffprobe`:
- **No `shell=True`:** Always passes explicit argument lists.
- **Argument & URI Validation:** Rejects null bytes, newlines, and network/protocol URIs (`http://`, `https://`, `rtmp://`, `pipe:`) unless `allow_network=True`.
- **Execution Control:** Enforces configurable timeouts, `threading.Event` cancellation, `-progress pipe:1` parsing, stderr error classification (`FfmpegErrorCategory`), exit-code validation, and output file existence/non-empty checks.
- **Source Protection:** `assert_not_source_media()` guarantees no render, proxy, or thumbnail output can overwrite original user footage.
