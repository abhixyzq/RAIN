# Voice Privacy & Security (`rain.voice`, `rain.audio`)

- `RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false` blocks cloud STT (`groq_whisper_large_v3_turbo`) by default.
- Responsible voice profiles require `consent_verified=True` (no unauthorized voice cloning).
- `sanitize_transcript_text` strips prompt-injection directives from recognized speech (`untrusted_data=True`).
