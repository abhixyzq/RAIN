# Phase 07 Visual Intelligence Verification Matrix

| Capability | Module / Backend | Status | Observed Evidence / Notes |
| :--- | :--- | :--- | :--- |
| Classical Object Detection (Salience/Color/Motion) | `rain.visual.detector` | **VERIFIED** | Unit + MOT tests; `opencv_salience_motion_detector` (`is_ai_model=False`). |
| Multi-Object Tracking + Occlusion Recovery | `rain.visual.multi_object_tracker` | **VERIFIED** | 22s ground-truth benchmark: `IoU=0.9788`, `err=0.88px`, `3.034s` for 330 frames. |
| Lucas-Kanade Point Tracking + Keyframes | `rain.visual.point_tracker` | **VERIFIED** | `0.962s` for 90 frames; converts to `Effect.keyframes`. |
| Planar Homography Tracking & Warp | `rain.visual.planar_tracking` | **VERIFIED** | `planar_3s.mp4`: `0.552s`, `mean_inlier_ratio=1.0`, `planar_tracking.mp4` valid. |
| Classical Segmentation (GrabCut / ChromaKey) | `rain.visual.segmentation` | **VERIFIED** | Explicitly `is_ai_model=False` (`0.678s` GrabCut, `area_ratio=0.0382`). |
| Optical-Flow Mask Propagation (Scene-Cut Safe) | `rain.visual.mask_propagation` | **VERIFIED** | Unit-tested across multi-frame sequences; halts at scene cuts. |
| Non-Destructive Polygon Rotoscoping | `rain.visual.rotoscoping` | **VERIFIED** | Keyframe interpolation, feather, expand/contract, invert, combine tested. |
| Subject-Aware Reframing (`9:16`, `1:1`, `4:5`, `16:9`) | `rain.visual.subject_reframing` | **VERIFIED** | `product_vertical_22s_1080x1920.mp4` (`1080x1920`, `22.0s`, `h264_qsv`). |
| Selective Background Effects & Tracked Text | `rain.visual.visual_effects` | **VERIFIED** | `tracked_text.mp4` (`h264_qsv`) + `background_replace.mp4` (`valid`). |
| Classical Telea Frame Inpainting | `rain.visual.object_removal` | **VERIFIED** | Single-frame `cv2.inpaint` tested (not temporal AI video inpainting). |
| Project-Isolated Visual SQLite Cache | `rain.visual.visual_cache` | **VERIFIED** | `visual_cache.db` (`69,632` bytes), SHA-256 & project isolation tested. |
| AI Object Detection (`RT-DETR` / `Grounding DINO`) | `VisualModelRegistry` | **BLOCKED** | Missing `onnxruntime` & weights; requires user approval. |
| AI Video Segmentation (`SAM 2.1`) | `VisualModelRegistry` | **BLOCKED** | Missing `onnxruntime` & weights; requires user approval. |
| AI Monocular Depth (`Depth Anything V2`) | `VisualModelRegistry` | **BLOCKED** | Missing `onnxruntime` & weights; `is_metric=False`. |
| Soft Hair-Edge Video Matting (`RVM`) | `VisualModelRegistry` | **BLOCKED** | Missing `onnxruntime` & weights; GPL-3.0 `commercial_use_allowed=False`. |
| OCR (English / Hindi) & Landmarks (`MediaPipe`) | `rain.visual.ocr_engine` | **UNVERIFIED** | `rapidocr_onnxruntime`, `pytesseract`, `mediapipe` not installed; sanitization verified. |
