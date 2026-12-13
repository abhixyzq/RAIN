# Color Scopes (`rain.edit.color_scopes`)

`compute_color_scopes(image_path)` uses OpenCV and NumPy to compute machine-readable scope metrics (`ColorScopesReport`):

- `luma_mean`, `luma_std`, `clipping_low_ratio`, `clipping_high_ratio`
- `saturation_mean`, `r_mean`, `g_mean`, `b_mean`
- 32-bin histograms (`luma_histogram_32`, `r_histogram_32`, `g_histogram_32`, `b_histogram_32`)
- 32-column waveform profile (`waveform_columns_32`)
