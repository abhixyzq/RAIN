# Effect Graph Compiler (`rain.edit.effect_graph`)

`compile_clip_video_filters(clip, ...)` and `compile_clip_audio_filters(clip, ...)` deterministically compile enabled `Clip.effects` in `order` into FFmpeg filter strings for `FfmpegRenderBackend`:

- Video: `color_correction`, `color_grade`, `lut_3d`, `keyframed_zoom` (`zoompan`), `text_overlay` (`drawtext`), `fade_in`, `fade_out`, `scale`, `crop`.
- Audio: `fade_in` (`afade`), `fade_out` (`afade`), `audio_loudnorm` (`loudnorm`), `audio_pan` (`stereotools` / `pan`), `volume`.
