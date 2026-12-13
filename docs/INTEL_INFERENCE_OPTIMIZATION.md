# Intel Hardware Optimization (`rain.visual` + `rain.render`)

Revalidated host hardware:
- Windows 11, `13th Gen Intel(R) Core(TM) i5-1335U` (12 logical cores), `15.69 GB` RAM (`1.77 GB` available during audit), `Intel(R) Iris(R) Xe Graphics` (no CUDA), `92.34 GB` free disk.
- `onnxruntime` and `openvino` are **not installed** on the host; therefore Intel GPU AI inference is `UNVERIFIED` / `BLOCKED` awaiting runtime installation approval.
- Video encoding uses verified Intel Quick Sync (`h264_qsv`) via FFmpeg (`2.281s` to encode 22s `1080x1920`), while classical CV runs on CPU via OpenCV/NumPy (`3.034s` MOT across 330 frames).
