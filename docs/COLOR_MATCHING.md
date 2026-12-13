# Automatic Color Matching (`rain.edit.color_matching`)

`compute_color_match(source_image, reference_image, intensity=0.5)` compares `ColorScopesReport` statistics between a source frame and reference frame and produces:

- `ColorCorrectionParams` (bounded brightness, contrast, saturation, temperature, tint adjustments scaled by `intensity`)
- Explainable before/after delta notes preserving intentional differences when `intensity < 1.0`.
