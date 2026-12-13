# Audio & Voice Model Registry (`rain.audio.audio_registry`, `rain.voice.voice_registry`)

- **VERIFIED (Local Deterministic DSP):** `ffmpeg_audio_dsp`, `scipy_numpy_beat_analysis`, `procedural_sound_synth`.
- **BLOCKED (Awaiting User Approval):**
  - `deepfilternet3` (~42 MB, MIT/Apache-2.0)
  - `htdemucs` (~85 MB, MIT, ~1.2 GB RAM)
  - `kokoro_82m_onnx` (~320 MB, Apache-2.0, EN/HI)
  - `indic_parler_tts` (~2.4 GB, Apache-2.0, HI/EN/Hinglish)
  - `piper_tts_onnx` (~65 MB, MIT/CC0, CPU ONNX)
  - `faster_whisper_small` (~460 MB, MIT, CPU CTranslate2 STT)
  - `groq_whisper_large_v3_turbo` (Blocked by `RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false`)
