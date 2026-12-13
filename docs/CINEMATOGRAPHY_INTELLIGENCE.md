# RAIN — Cinematography Intelligence

`rain.vision.shot_analyzer` and `rain.vision.motion_analyzer` compute:
- Dense Farneback optical flow (`mean_motion_magnitude`, `dominant_pan_x`, `dominant_tilt_y`, `zoom_indicator`, `shake_score`, `is_static_camera`).
- Canny edge-density composition (`subject_center_x/y`, `negative_space_ratio`, `composition_balance`, `b_roll_suitability_score`).
- Heuristic `shot_scale` is explicitly marked `is_measured=False` with low confidence unless refined by authorized multimodal vision.
