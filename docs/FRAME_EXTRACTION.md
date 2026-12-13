# RAIN — Frame Extraction

`rain.vision.frame_extractor.extract_adaptive_frames` samples video frames cleanly with:
- Strategies: `fixed_interval`, `scene_boundary`, `keyframe`, `motion_aware`.
- Exact source timestamps (`timestamp_seconds`), aspect-ratio-preserving resizing (`max_width`), perceptual hashing (`imagehash.phash`), duplicate frame flagging (`is_duplicate_of`), and disk caching without modifying original media.
