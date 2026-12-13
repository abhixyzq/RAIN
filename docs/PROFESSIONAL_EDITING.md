# RAIN Professional Editing Overview (v0.6.0)

Phase 06 expands RAIN from basic sequential cutting into a non-destructive, deterministic, hardware-aware professional editing engine (`rain.edit`, `rain.timeline.operations`, `rain.render.ffmpeg_backend`, `rain.bridge`, and `rain edit` CLI).

## Core Architecture

- **Non-Destructive Source Protection:** Original source media is never modified or overwritten; SHA-256 hashes of all inputs are preserved across renders and revisions.
- **Typed Effect & Timeline Schemas:** Every effect, keyframe, transition, and timeline operation is validated with Pydantic v2 and `RationalTime` exact rational arithmetic.
- **Safe Filtergraph Compilation:** AI agents and prompt revisions mutate structured timeline/effect models rather than raw FFmpeg strings; all text and LUT paths pass `rain.core.security` sanitization.
- **Hardware-Aware Execution:** Targets Intel Quick Sync (`h264_qsv` / `hevc_qsv`) on compatible Intel Iris Xe hosts with automatic verified fallback to `libx264` / `libx265`.
