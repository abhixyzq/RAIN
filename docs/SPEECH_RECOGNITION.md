# Speech Recognition (`rain.voice.speech_provider`)

`check_stt_availability` and `require_stt_backend` fail closed (`SttRuntimeUnavailableError`) when `faster_whisper` is not installed or when `groq_whisper_large_v3_turbo` is blocked by `RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false`. `sanitize_transcript_text` strips prompt-injection patterns from any transcript.
