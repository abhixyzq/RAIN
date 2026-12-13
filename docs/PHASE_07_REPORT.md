# RAIN Phase 07 Report — v0.7.0

**Project:** RAIN — Rendering & Artificial Intelligence Network  
**Version:** `0.7.0`  
**Status:** Complete (Classical CV & Tracking Verified; AI CV Weights Approval-Gated)

---

## 1. Executive Summary

Phase 07 implements `rain.visual`, integrating deterministic object detection, multi-object tracking with occlusion recovery, Lucas-Kanade point tracking, ORB+RANSAC planar homography tracking, GrabCut/Chroma-Key segmentation, optical-flow mask propagation, polygon rotoscoping, Telea frame inpainting, subject-aware reframing, selective background effects, tracked `drawtext` rendering, SQLite visual caching, and `rain visual` CLI diagnostics.

All **59 automated tests** pass (`59 passed in 56.10s`), and a **22.0-second `1080x1920` vertical production demonstration** was rendered with Intel Quick Sync (`h264_qsv`) while preserving original source media (`source_hashes_identical: true`) at `$0.00` runtime cost.

## 2. Phase 06 Audit Findings & Corrections

- Corrected `docs/EFFECT_ARCHITECTURE.md` and `docs/PHASE_06_REPORT.md` to clarify that `EffectRegistry` registers **12** effect definitions while `PHASE_06_EXECUTABLE_EFFECTS` contains **15** identifiers (the 12 + `volume`, `scale`, `crop`).
- Documented that Phase 06's demo was `4.5s` (Phase 07 now delivers a `22.0s` demo), that Kdenlive/DaVinci Resolve exports are `PARTIAL` (file export verified without live GUI import), and that Phase 06 used deterministic revisions (`0` cloud API calls, `$0.00`).
- Verified Phase 06 rendered frames with OpenCV (`v1_frame0_bgr_mean: [113.68, 129.64, 130.99]`, `v2_frame0_bgr_mean: [107.36, 129.51, 137.55]`, `v1_v2_mid_diff_mean: 55.48`).

## 3. Hardware Revalidation & Model Policy

- **Host:** Windows 11 (`10.0.26300`), `13th Gen Intel(R) Core(TM) i5-1335U` (12 logical cores), `15.69 GB` RAM (`1.77 GB` available during audit), `Intel(R) Iris(R) Xe Graphics` (no CUDA), `92.34 GB` free disk, FFmpeg `9.0.2-full_build` (`h264_qsv` verified).
- **Installed CV Stack:** `cv2`, `numpy`, `PIL`, `scipy`.
- **Not Installed / Approval-Gated (`BLOCKED`):** `onnxruntime`, `openvino`, `mediapipe`, `pytesseract`, `rapidocr_onnxruntime`, `ultralytics`, and AI model weights (`rtdetr_l_onnx`, `grounding_dino_tiny`, `sam2_1_hiera_tiny`, `depth_anything_v2_small_onnx`, `rvm_mobilenetv3_onnx`, `paddleocr_v4`). Zero weights were downloaded without approval.

## 4. Measured Tracking Accuracy, Benchmarks & Rendered Outputs

### Ground-Truth Tracking & CV Latency (`renders/phase07_demo/`)
- **Multi-Object Tracking (330 frames, `1280x720`, 5-frame occlusion):** `mot_latency_sec = 3.034s`, `ground_truth_mean_iou = 0.9788`, `ground_truth_mean_center_err_px = 0.88 px`, `track_frames = 325`, `occlusions_detected = 1`, `continuity_ratio = 0.9848`, `jitter_px = 2.271`.
- **Lucas-Kanade Point Tracking (90 frames):** `0.962s`.
- **Planar Homography Tracking (45 frames):** `0.552s`, `planar_mean_inlier_ratio = 1.0`.
- **GrabCut Segmentation (single frame):** `0.678s`, `grabcut_area_ratio = 0.0382`.

### Rendered Production Outputs & Interchange
| Artifact | Resolution | Encoder | Duration | Render Time | Size / Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `product_vertical_22s_1080x1920.mp4` | `1080x1920` | `h264_qsv` (`fallback=false`) | `22.0s` | `2.281s` (`24.94s` total pipeline) | `650,753` bytes |
| `tracked_text.mp4` | `1280x720` | `h264_qsv` (`fallback=false`) | `3.0s` | `0.594s` | `45,051` bytes |
| `planar_tracking.mp4` | `640x360` | `mp4v` | `3.0s` | — | FFprobe `valid` |
| `background_replace.mp4` | `1280x720` | `mp4v` | `22.0s` | — | FFprobe `valid` |
| `product_22s.otio` / `product_22s.kdenlive` | — | — | `22.0s` | — | `1` clip exported |

- **Source Media Integrity:** `source_hashes_identical: true`.
- **Visual Cache:** `visual_cache.db` (`1` entry, `69,632` bytes).
- **Cloud API Usage & Charges:** `0` calls, `$0.00`.

## 5. Automated Tests

- Command: `.venv\Scripts\pytest.exe`
- Result: **59 passed in 56.10s** (0 failed, 0 skipped).
