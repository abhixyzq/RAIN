# RAIN — Scene Detection

`rain.vision.scene_detector` uses PySceneDetect (`ContentDetector` for hard cuts, `AdaptiveDetector` for adaptive cuts) plus representative midpoint frame extraction and `phash` duplicate-scene detection. Also provides deterministic `merge_scenes()` and `split_scene()` operations. Gradual dissolves/wipes are not assumed to be reliably detected by hard-cut thresholds.
