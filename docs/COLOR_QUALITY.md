# Color Quality (`video_quality.py`)

**Version:** RAIN v0.12.0

## Exposure & Clipping Checks

`analyze_video_frames_streaming` measures per-frame grayscale luma, near-black pixel percentage (`<= 5`), and near-white pixel percentage (`>= 250`) to detect underexposed/black frames and highlight clipping without loading full videos into RAM.
