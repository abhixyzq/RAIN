# Multi-Object Tracking (`rain.visual.multi_object_tracker`)

`track_objects_in_video` tracks multiple objects using IoU, normalized centroid proximity, and 16-bin HSV histogram similarity with persistent `track_id`s, `OcclusionEvent` intervals, and `TrackingConfidence`.

- **Measured Ground-Truth Benchmark (22s / 330 frames):** `mot_latency_sec = 3.034s`, `ground_truth_mean_iou = 0.9788`, `ground_truth_mean_center_err_px = 0.88 px`, `continuity_ratio = 0.9848` across a 5-frame occlusion.
