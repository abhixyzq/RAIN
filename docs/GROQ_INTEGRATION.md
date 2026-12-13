# RAIN — Groq Integration

- **Official Docs:** https://console.groq.com/docs (Verified: 2026-12-13)
- **Endpoint:** `https://api.groq.com/openai/v1` (OpenAI-compatible REST)
- **Authentication:** `Authorization: Bearer <GROQ_API_KEY>` (read from `.env` / environment, never logged)
- **Free-Tier Eligibility:** Card-free Groq Free Plan with per-model RPM/RPD/TPM/TPD limits (e.g., ~30 RPM, ~1,000 RPD, ~8,000 TPM baseline).
- **Capabilities:** Dynamic `/models` discovery, chat completion, streaming SSE, JSON mode (`response_format`), tool calling, and prepared Phase 04 Whisper STT interface (blocked unless `RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=true`).
