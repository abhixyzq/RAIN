# Motion Quality (`video_quality.py`)

**Version:** RAIN v0.12.0

## Motion & Frozen-Frame Detection

`analyze_video_frames_streaming` computes consecutive sampled-frame mean absolute pixel difference (`mean_frame_diff`) and flags `FROZEN_FRAMES` (`MEDIUM`) when motion stalls below `0.4` across multiple sampled frames.
