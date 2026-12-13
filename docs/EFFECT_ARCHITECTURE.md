# RAIN Effect Architecture (`rain.edit.effects`)

## Registry & Lifecycle

`EffectRegistry` (built via `build_default_effect_registry()`) manages **12** registered executable effect definitions:

- `fade_in`, `fade_out`
- `color_correction`, `color_grade`, `lut_3d`
- `keyframed_zoom`, `keyframed_opacity`
- `stabilize`, `freeze_frame`, `text_overlay`
- `audio_loudnorm`, `audio_pan`

(Three additional Phase 02 baseline identifiers — `volume`, `scale`, and `crop` — are included in `PHASE_06_EXECUTABLE_EFFECTS` on `rain.timeline.models` for 15 total executable effect types.)

Each `EffectDefinition` declares `effect_type`, `version`, `category`, `media_types`, `supports_keyframes`, `ffmpeg_executable`, `license`, and `parameter_schema`.

## Stack Operations

- `attach_effect(clip, effect_type, parameters)`
- `enable_effect(clip, effect_id, enabled=True)`
- `reorder_effects(clip, ordered_ids)`
- `remove_effect(clip, effect_id)`
- `serialize_stack(clip)` / `restore_stack(clip, payload)`
