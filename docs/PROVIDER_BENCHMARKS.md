# RAIN — Provider Benchmarks (Phase 03.2 Measured Results)

All benchmarks were executed live on 2026-12-13 using `rain ai benchmark` on Windows 11 (`Intel Core i5-1335U`, `15.69 GB` RAM) under `FREE_ONLY` mode:

| Provider | Model | Status | Avg Latency | Avg Speed | Pass Rate | Observed Notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Groq** | `openai/gpt-oss-20b` | **PARTIAL / VERIFIED** | `1203.0 ms` | `111.83 tok/s` | `50%` (2/4) | Fast English & Hinglish; `structured_intent` failed at `256` max_tokens due to reasoning trace truncation (resolved with `2000` max_tokens in Nexus). |
| **Gemini** | `gemini-2.5-flash` | **DEPRECATED / 404** | `820.25 ms` | — | `0%` (0/4) | API returned HTTP 404 recommending `gemini-3.5-flash-lite`. |
| **Gemini** | `gemini-3.5-flash-lite` | **VERIFIED** | `1203.0 ms` | `22.96 tok/s` | `75%` (3/4) | Passed English, Hindi, and Hinglish; failed strict JSON schema on bare prompt. |
| **OpenRouter** | `google/gemma-4-26b-a4b-it:free` | **PARTIAL / RATE-LIMITED** | `1226.75 ms` | `10.14 tok/s` | `25%` (1/4) | Passed English (`2860 ms`); subsequent rapid requests hit upstream HTTP 429. |
