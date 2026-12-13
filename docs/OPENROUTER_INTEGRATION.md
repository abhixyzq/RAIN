# RAIN — OpenRouter Integration

- **Official Docs:** https://openrouter.ai/docs (Verified: 2026-12-13)
- **Endpoint:** `https://openrouter.ai/api/v1`
- **Authentication:** `Authorization: Bearer <OPENROUTER_API_KEY>`
- **Zero-Cost Enforcement:** Never relies solely on `:free` in a model ID; inspects `pricing.prompt`, `pricing.completion`, `pricing.request`, and `pricing.image` to verify all components equal `0.0`. Sends `"provider": {"allow_fallbacks": false}` on every request to prevent upstream fallback to paid models, and records the actual routed `model` returned.
