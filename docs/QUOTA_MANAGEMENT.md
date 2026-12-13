# RAIN — Quota Management

`rain.ai.quota.QuotaManager` tracks observed per-provider usage and rate-limit headers (`x-ratelimit-remaining-requests`, `x-ratelimit-remaining-tokens`, `retry-after`) without inventing remaining quota values:
- Records daily UTC request and input/output token counts.
- Enforces cooldown periods on HTTP 429 and computes jittered exponential backoff (`compute_backoff_seconds`).
- Works with `RainCloudGateway` to fail over automatically to another verified free provider when a provider's quota is exhausted.
