# RAIN — Agent Architecture

## 1. Framework Evaluation
- **LangGraph / Hermes Agent:** Evaluated as optional future integrations. Neither is required as a core dependency in Phase 03 to avoid unnecessary runtime complexity and keep RAIN's orchestration independent.
- **RAIN Native Controlled Runner (`rain.ai.agent.ControlledAgentRunner`):** Lightweight, typed, deterministic execution loop with configurable logical roles (`master_director`, `footage_analyst`, etc.) sharing a single inference backend.

## 2. Execution Controls
- Enforces `ExecutionPolicy`: `max_steps`, `max_retries`, `max_execution_seconds`, `RainGuardian` provider/tool authorization, `cancel_event`, and `CostUsageTracker` logging.
- Validates all generated `EditingPlan` outputs against Pydantic v2 schemas before acceptance.
