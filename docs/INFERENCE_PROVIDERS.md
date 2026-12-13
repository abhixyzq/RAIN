# RAIN — Inference Providers

## 1. Local Providers
- **Ollama (`rain.ai.providers.ollama.OllamaProvider`):** Connects to `http://127.0.0.1:11434` via `httpx` (MIT-licensed Ollama runtime). Supports `/api/tags`, `/api/show`, `/api/chat` (non-streaming, NDJSON streaming, `format` JSON schema, `tools`), and `/api/embed`. Classified `ZERO_LOCAL`.
- **Alternative Backends Evaluated:** `llama-cpp-python` (deferred: requires C++ toolchain/CMake build on Windows when no wheel matches), `OpenVINO GenAI` (planned for Phase 03+/04 Intel iGPU vision/embedding acceleration without duplicating heavy LLM runners).

## 2. Optional Free Cloud Providers
- **`OptionalFreeCloudProvider` (`rain.ai.providers.free_cloud`):** Disabled by default (`enabled=False`, `billing_verified_free=False`). Requires explicit user configuration, verified free-tier billing status, rate-limit handling (including HTTP 429), and never uploads raw user footage automatically.
