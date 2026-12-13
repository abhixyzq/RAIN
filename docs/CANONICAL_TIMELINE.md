# RAIN — Canonical Timeline Architecture

## 1. Overview
`rain.timeline.models` defines the authoritative, editor-independent internal representation for RAIN projects (`schema_version = "1.0.0"`).

## 2. Rational Time Representation
- `RationalTime(value: int, rate_num: int, rate_den: int)` uses Python `fractions.Fraction` internally to eliminate floating-point drift across fractional frame rates (`23.976` = `24000/1001`, `29.97` = `30000/1001`, `59.94` = `60000/1001`).
- `TimeRange(start, duration)` provides exact overlap and end-time calculations.

## 3. Core Entities
- **Project:** `id`, `name`, `schema_version`, `project_version`, timestamps, `media_references`, `output_settings`, `timelines`, `active_timeline_id`, `operation_history`.
- **Timeline:** `id`, `name`, `frame_rate_num/den`, `width`, `height`, `tracks`, `markers`.
- **Track:** `video`, `audio`, `subtitle`, `graphics` kinds; `order`, `visible`, `muted`, `locked`, `clips`, `transitions`.
- **Clip:** `source_path`, `source_in`, `source_out`, `timeline_start`, `speed`, `reverse`, `transform`, `crop`, `opacity`, `volume`, `audio_channel_map`, `effects`, `metadata`.
- **Transition & Effect:** `Transition` (`crossfade`, `dip_to_black`, `wipe`, `audio_crossfade`) with overlap validation; `Effect` with `order`, `enabled`, `keyframes`.

## 4. Schema vs. Renderer Support
- **Schema-Supported:** All track kinds, transforms, crops, reverse playback, keyframes, and extensible effects (`KNOWN_SCHEMA_EFFECTS`).
- **Phase 02 FFmpeg Renderer Executable:** Sequential multi-clip composition, trimming, scaling with aspect preservation, playback speed, audio mixing, volume, and `fade_in` / `fade_out` (`PHASE_02_EXECUTABLE_EFFECTS`). Unsupported effects raise `UnsupportedRenderOperationError` instead of being silently ignored.
