# Audio Mastering (`rain.audio.audio_mastering`)

`master_audio` applies `acompressor`, EBU R128 `loudnorm`, and `alimiter`, then verifies the output with `analyze_audio_signal` (`mastered_audio.wav`: `target_lufs: -14.0`, `measured_lufs: -13.7`, `measured_peak_dbfs: -2.84`, `within_tolerance: true`).
