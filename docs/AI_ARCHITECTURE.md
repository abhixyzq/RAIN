# RAIN — AI Architecture (Phase 03)

## 1. Overview
`rain.ai` provides RAIN's modular, zero-mandatory-cost AI intelligence, model management, context engineering, tool/skill execution, and bounded agent orchestration.

## 2. Core Layers
- **Unified Inference (`rain.ai.providers`):** Provider-agnostic `InferenceProvider` ABC, normalized `InferenceRequest` / `InferenceResponse`, `ProviderCapabilities`, and `ProviderRegistry`.
- **Model Management (`rain.ai.model_hub`, `rain.ai.huggingface`):** SQLite `ModelHub` + optional anonymous-first Hugging Face inspector/downloader with approval gates.
- **Resource & Cost Governance (`rain.ai.resource_manager`, `rain.ai.router`, `rain.ai.cost_tracker`):** Dynamic available-RAM budgeting, capability-based routing, and `FREE_ONLY` cost tracking.
- **Intelligence & Context (`rain.ai.cortex`, `rain.ai.structured`):** Constraint-preserving token budgeting and schema-constrained Pydantic outputs with bounded JSON repair.
- **Execution & Safety (`rain.ai.guardian`, `rain.ai.tools`, `rain.ai.skills`, `rain.ai.agent`, `rain.ai.memory`, `rain.ai.benchmark`):** Policy enforcement, prompt-injection isolation, read-only Phase 02 tool wrappers, declarative skills, bounded agent runner, project-isolated SQLite memory, and reproducible benchmarking.
