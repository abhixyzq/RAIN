# Planar Tracking (`rain.visual.planar_tracking`)

`track_planar_surface` uses ORB keypoints, Hamming `BFMatcher`, and `cv2.findHomography(..., cv2.RANSAC)` to compute per-frame 3x3 homographies and 4-point corner pins.

- **No Silent Downgrade:** Never falls back to 2D translation; explicitly sets `visible=False` when inlier ratio drops below `0.25` and documents texture/blur/perspective limitations.
- **Measured Demo (`planar_3s.mp4`):** `planar_latency_sec = 0.552s`, `planar_mean_inlier_ratio = 1.0`.
