# RAIN — Cloud AI Privacy & Security

- **Credential Hygiene:** `.env` is gitignored; `get_credential_presence()` exposes boolean availability only; `redact_secrets()` masks `gsk_`, `AIza`, and `sk-or-v1-` prefixes in logs.
- **SSRF & Endpoint Allowlist:** `ZeroCostFirewall.validate_trusted_endpoint()` restricts cloud traffic strictly to HTTPS endpoints on `api.groq.com`, `generativelanguage.googleapis.com`, and `openrouter.ai`.
- **Media Upload Boundary:** `RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false` blocks all image/video/audio uploads in Phase 03.2 (`MultimodalPrepRequest.assert_upload_authorized()`).
- **Untrusted Output:** All remote model outputs are parsed as untrusted JSON data and validated programmatically via Pydantic v2.
