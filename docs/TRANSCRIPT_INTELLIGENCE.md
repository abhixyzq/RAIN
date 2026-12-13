# RAIN — Transcript & Audio Intelligence

- **Offline Audio DSP (`rain.vision.audio_analyzer`):** Measures peak/RMS dBFS, clipping, estimated noise floor, silence intervals, speech activity ratio, onset timestamps, and estimated BPM without cloud calls.
- **Speech-to-Text (`rain.vision.transcript_analyzer`):** Defines `SpeechTranscriptionBackend` and `GroqWhisperPlaceholderBackend` (blocked when `RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false`). All recognized transcripts are sanitized against prompt injection.
