# Intelligent Audio Ducking (`rain.audio.audio_ducking`)

`apply_speech_ducking` computes a 20 ms speech RMS envelope with configurable `duck_db`, `threshold_db`, `attack_sec`, and `release_sec` (`audio_ducking_demo.wav`: `speech_active_ratio: 0.663`, `min_applied_gain_db: -10.0`, `mean_applied_gain_db: -5.46`).
