# RAIN — Cloud AI Architecture (Phase 03.2)

## 1. Overview
Phase 03.2 introduces a cloud-first, strictly zero-cost AI gateway (`rain.ai.gateway.RainCloudGateway`) built on top of Phase 03's `InferenceProvider` abstraction while keeping local inference infrastructure (`OllamaProvider`, `ModelHub`) intact for optional future use.

## 2. Core Components
- **Providers (`rain.ai.providers`):** `GroqProvider`, `GeminiProvider`, `OpenRouterProvider` over `httpx` (HTTPS + TLS verification, zero extra SDK bloat).
- **Zero-Cost Firewall (`rain.ai.firewall`):** Fail-closed policy gate verifying endpoint allowlist, pricing (`== 0.0`), account eligibility, and privacy/media upload rules.
- **Quota & Pulse (`rain.ai.quota`, `rain.ai.pulse`):** Observed rate-limit tracking, jittered exponential backoff, and `CLOSED`/`OPEN`/`HALF_OPEN` circuit breakers.
- **Cache & Nexus (`rain.ai.cache`, `rain.ai.nexus`):** Project-isolated SQLite response cache and bounded multi-model planning/review orchestration.
