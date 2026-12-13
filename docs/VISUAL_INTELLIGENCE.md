# RAIN Visual Intelligence (`rain.visual`) — v0.7.0

`rain.visual` provides deterministic, zero-mandatory-cost computer vision and tracking integrated directly with `rain.timeline`, `rain.edit`, `rain.render`, and `rain visual` CLI.

- **Classical CV (Active & Verified):** OpenCV salience/color/motion detection, IoU+HSV Multi-Object Tracking, Lucas-Kanade optical flow point tracking, ORB+RANSAC planar homography tracking, GrabCut & HSV Chroma-Key segmentation, optical-flow mask propagation, polygon rotoscoping, Telea frame inpainting, subject-aware reframing, and selective background effects.
- **AI CV Models (Approval-Gated):** RT-DETR, Grounding DINO, SAM 2.1, Depth Anything V2, RVM, PaddleOCR, and MediaPipe are registered in `VisualModelRegistry` and dynamically marked `BLOCKED` until runtime packages and model weights are explicitly approved and installed.
