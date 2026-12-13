# Transition Engine (`rain.edit.transitions`)

RAIN maps canonical `Transition` definitions directly to FFmpeg `xfade` (video) and `acrossfade` (audio) filters.

## Supported Transitions (15 Mapped Styles)

`hard_cut`, `cross_dissolve`, `crossfade`, `fade_to_black`, `fade_from_black`, `dip_to_white`, `wipe_left`, `wipe_right`, `wipe_up`, `wipe_down`, `slide_left`, `slide_right`, `push_left`, `zoom_in`, `radial`, `circle_open`, `pixelize`, `smooth_left`, `smooth_right`.

## Handle Validation

`validate_transition_handles(outgoing, incoming, duration_seconds)` enforces that transitions have positive duration and do not exceed available clip durations, preventing invalid negative offsets or silent gaps.
