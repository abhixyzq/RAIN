# RAIN — Inference Cache

`rain.ai.cache.InferenceCache` stores project-isolated responses in SQLite:
- Keys are SHA-256 fingerprints (`compute_request_fingerprint`) of `(project_id, provider_id, model_id, prompt, messages, json_schema, temperature, ai_mode)`.
- Never caches credentials, empty responses, or failed requests.
- Enforces `project_id` isolation on reads and supports `invalidate_project(project_id)`.
