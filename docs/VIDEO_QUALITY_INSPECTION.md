# Video Quality Inspection (`video_quality.py`)

**Version:** RAIN v0.12.0

## 1. Streaming Frame Analysis

`analyze_video_frames_streaming(video_path, expected_width=None, expected_height=None, sample_interval_sec=0.5, max_samples=60)` samples frames sequentially via OpenCV `VideoCapture` without loading entire videos into RAM:

- **Luma & Exposure:** Computes mean grayscale luma per sampled frame; flags `BLACK_FRAME` when mean luma `< 10.0`.
- **Motion / Frozen Frames:** Computes mean absolute pixel difference between consecutive sampled frames; flags `FROZEN_FRAMES` when frame-to-frame delta `< 0.4` across multiple samples.
- **Sharpness / Blur:** Computes Laplacian variance; records mean sharpness score.
- **Clipping:** Tracks percentage of near-black (`<= 5`) and near-white (`>= 250`) pixels.

## 2. Full-Reference Metrics (FFmpeg)

`compute_full_reference_ssim_psnr(reference_path, distorted_path, runner=...)` runs FFmpeg `ssim` and `psnr` filters locally (`shell=False`) and parses `All:<ssim>` and `average:<psnr>` directly from FFmpeg stderr.
