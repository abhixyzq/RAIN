# Point & Feature Tracking (`rain.visual.point_tracker`)

`track_points_lk` uses `cv2.goodFeaturesToTrack` and pyramidal Lucas-Kanade optical flow (`cv2.calcOpticalFlowPyrLK`) with forward-backward consistency filtering and moving-average smoothing.

`point_track_to_keyframes` converts tracked 2D coordinates directly into `rain.timeline.models.Effect` keyframes (`x`, `y`).
