# Selective Object-Based Effects (`rain.visual.visual_effects`)

- `tracked_text`: compiled into FFmpeg `drawtext` with piecewise animated `x`/`y` expressions (`tracked_text.mp4` verified via `h264_qsv`).
- `render_tracked_reframe_and_selective_video`: renders subject-aware reframing + selective background `desaturate`/`blur`/`darken`/`replace` + tracked label (`product_vertical_22s_1080x1920.mp4` verified).
- `render_planar_perspective_overlay`: warps graphics onto tracked planar quads (`planar_tracking.mp4` verified).
