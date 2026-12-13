# RAIN — Visual Quality Analysis

`rain.vision.quality_analyzer.analyze_frame_quality` measures deterministic OpenCV metrics:
- Laplacian variance (`blur_laplacian_var` / `sharpness_score`), luminance (`brightness_mean`), contrast (`contrast_std`), saturation (`saturation_mean`), under/overexposure ratios, clipping ratio, Gaussian-residual noise estimate, and black/frozen frame detection.
- Computes explainable `overall_technical_score` with `QualityPriorities` and `metric_contributions`. Technical scores never auto-reject intentionally dark or bokeh footage.
