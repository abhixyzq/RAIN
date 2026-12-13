# RAIN — Hardware Acceleration Engine

`rain.media.hwaccel` never assumes a listed FFmpeg encoder works until it passes an actual synthetic encode smoke test (`testsrc2`, 0.2s):
- Evaluates `h264_qsv`, `hevc_qsv`, `h264_nvenc`, `libx264`, and `libx265`.
- On the current Intel Core i5-1335U + Intel Iris Xe host, `h264_qsv`, `hevc_qsv`, `libx264`, and `libx265` all pass real smoke tests (`h264_nvenc` is unavailable as expected without NVIDIA hardware).
- `FfmpegRenderBackend` and `create_proxy` select the verified hardware encoder when `prefer_hardware=True` and automatically fall back to `libx264`/`libx265` if hardware encoding fails at runtime.
