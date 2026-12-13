# RAIN — Multi-Model Orchestration (RAIN Nexus)

`rain.ai.nexus.NexusOrchestrator` coordinates bounded multi-model collaboration across verified free cloud providers:
- **Planner Role:** Uses `RainCloudGateway` with failover (e.g., `groq/openai/gpt-oss-20b` -> `gemini/gemini-3.5-flash-lite` -> `openrouter/free`) to produce a schema-validated `EditingPlan` with bounded 1-step repair.
- **Deterministic Validation:** `validate_plan_against_project()` verifies asset references and raw footage duration before execution.
- **Cross-Model Reviewer:** Uses a second eligible free model (e.g., `gemini/gemini-3.5-flash-lite`) within `max_calls` budget to review constraint compliance and unsupported requests.
