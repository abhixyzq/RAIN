# Color Grading & 3D LUTs (`rain.edit.color_grading`)

## Prompt-Driven & Parametric Grading

- `ColorGradeParams`: shadow warmth/tint, midtone warmth, highlight warmth, filmic contrast, saturation, and overall `intensity`.
- `prompt_to_color_grade(prompt)`: translates natural-language grading directions (e.g., `"Warm cinematic highlights with cool shadows"`, `"Soft contrast and muted saturation"`, `"Dark dramatic commercial lighting"`) into validated `ColorGradeParams`.

## 3D `.cube` LUT Support

- `validate_cube_lut(lut_path)`: enforces `.cube` extension, local path safety (`validate_local_path`), and file existence.
- `generate_sample_cube_lut(path, size=17)`: generates valid mathematically defined 3D `.cube` LUT files without external downloads.
- Compiled to FFmpeg `lut3d` filter in `compile_clip_video_filters`.
