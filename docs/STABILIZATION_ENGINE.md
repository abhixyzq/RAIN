# Stabilization Engine (`rain.edit.stabilization`)

`stabilize_video(input_path, output_path, work_dir, ...)` executes real 2-pass FFmpeg VidStab stabilization:

1. **Pass 1:** `vidstabdetect=shakiness=...:accuracy=...:result=<trf>`
2. **Pass 2:** `vidstabtransform=input=<trf>:smoothing=...:zoom=...`

Produces a new stabilized file (`StabilizationResult`) without modifying original source media.
