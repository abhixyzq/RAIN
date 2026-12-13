# RAIN — Google Gemini Integration

- **Official Docs:** https://ai.google.dev/gemini-api/docs (Verified: 2026-12-13)
- **Endpoint:** `https://generativelanguage.googleapis.com/v1beta`
- **Authentication:** `x-goog-api-key` header (read from `.env` / environment, never logged or placed in URL query strings)
- **Free-Tier Eligibility:** Google AI Studio Free Tier covers Flash / Flash-Lite text & multimodal models (RPM/TPM/RPD per project; prompts may be reviewed outside EEA/UK). Pro/Imagen/Veo/TTS models are treated as `UNVERIFIED_CLOUD` and blocked under `FREE_ONLY`. Consumer Gemini subscriptions are treated as independent from API billing.
- **Capabilities:** Dynamic `/models` discovery, `generateContent`, `streamGenerateContent` (SSE), `responseMimeType: "application/json"`, function declarations, and Phase 04 multimodal preparation (uploads disabled in Phase 03.2).
