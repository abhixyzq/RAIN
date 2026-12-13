# Adaptive Token Budgeting (`rain.orchestration.adaptive_budget`)

Fixes the Phase 10 empty-output defect by distinguishing `visible_output_tokens`, `reasoning_headroom_tokens` (`+1000` for reasoning models), and `retry_boost` (`+600` per retry), ensuring models do not exhaust `max_tokens` before emitting JSON.
