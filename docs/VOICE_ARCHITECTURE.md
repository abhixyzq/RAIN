# RAIN Voice Architecture (`rain.voice`) — v0.8.0

`rain.voice` implements responsible voice profile management, multilingual text normalization (Hindi Devanagari, English, Hinglish), prompt-to-voice-direction parsing (`parse_voice_direction`), script-to-narration timing compilation, SRT/VTT/ASS/JSON subtitles + FFmpeg burn-in, and timing-aligned dubbing plans.

- **TTS & STT Status:** All AI speech synthesis (`kokoro_82m_onnx`, `indic_parler_tts`, `piper_tts_onnx`) and speech recognition (`faster_whisper_small`, `groq_whisper_large_v3_turbo`) backends are currently `BLOCKED` awaiting package/weight installation approval or external media upload authorization.
