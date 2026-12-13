# Color Correction (`rain.edit.color_correction`)

`ColorCorrectionParams` provides deterministic primary color correction compiled to FFmpeg `eq` and `colorbalance` filters:

- `exposure`, `brightness`, `contrast`, `saturation`, `gamma`
- `temperature` (warm/cool shift), `tint` (green/magenta shift)
- `shadows`, `highlights`

All parameters are bounded via Pydantic `Field` constraints to prevent invalid filter expressions.
