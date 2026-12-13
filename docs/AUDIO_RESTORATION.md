# Audio Restoration (`rain.audio.audio_restore`)

`enhance_and_restore_audio` runs non-destructive FFmpeg DSP (`highpass`, `lowpass`, optional `50/60Hz` `bandreject`, `afftdn` noise reduction, `equalizer` presence boost, `acompressor`, `loudnorm`) and returns before/after `AudioSignalReport` measurements (`restore_before_lufs: -12.93` -> `restore_after_lufs: -16.03`).
