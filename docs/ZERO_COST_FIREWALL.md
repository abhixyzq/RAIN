# RAIN — Zero-Cost Firewall

`rain.ai.firewall.ZeroCostFirewall` is a fail-closed policy gate executed before every cloud inference request:
- **Explicit States:** `FREE_MODEL_VERIFIED`, `FREE_TIER_UNVERIFIED`, `PAID_MODEL_BLOCKED`, `UNKNOWN_PRICING_BLOCKED`, `QUOTA_EXHAUSTED`, `PROVIDER_UNAVAILABLE`, `PRIVACY_RESTRICTION`, `BILLING_STATUS_UNVERIFIED`.
- **Rules:** Never interprets missing pricing as zero; blocks non-HTTPS or untrusted hosts (SSRF protection); blocks media uploads when `RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false`; caches verified decisions with a 300s TTL so stale pricing is revalidated.
