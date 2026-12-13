# RAIN Phase 11 Report — v0.11.0

**Project:** RAIN — Rendering & Artificial Intelligence Network  
**Version:** `0.11.0`  
**Status:** Complete (Live AI-Directed Counterfactual Production & Checkpoint Recovery Verified)

---

## 1. Executive Summary

Phase 11 resolves the Phase 10 empty AI response defect and implements `rain.orchestration`: a stateful, permission-scoped multi-agent workflow engine (`RainSupervisor`, `AgentRegistry`, `task_graph`, `CheckpointManager`, `ApprovalManager`, `adaptive_budget`, and `rain agent` / `rain workflow` / `rain produce` CLI).

All **73 automated tests** pass (`73 passed in 73.02s`), and a **live authorized free cloud AI counterfactual production + interrupt/resume test** (`groq/allam-2-7b`, `$0.00`) proved that distinct creative prompts produce distinct AI-generated `ProductionPlan`s that causally drive `1920x1080` rendered MP4s and editable OTIO timelines.

## 2. Phase 10 Defect Investigation & Resolution

- **Root Cause:** `OpenRouterProvider` routed `openrouter/free` to `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` with `max_tokens=200`. Reasoning tokens exhausted all `200` tokens (`finish_reason="length"`), leaving `content=""`. `RainCloudGateway.execute_with_failover` previously accepted empty `content` as `success=True` and cached it.
- **Fixes Applied:**
  - `src/rain/ai/providers/base.py` & `openrouter.py`: added `UsageMetrics.reasoning_tokens` and expanded `supports_reasoning` detection (`nemotron`, `reasoning`, `thinking`).
  - `src/rain/ai/gateway.py`: rejects empty visible output (`not resp.content.strip() and not resp.tool_calls`), prevents caching empty responses, and fails over to the next candidate.
  - `src/rain/orchestration/adaptive_budget.py`: allocates reasoning headroom (`+1000` tokens) and retry boosts (`+600` tokens).

## 3. Live AI-Directed Counterfactual & Recovery Verification (`renders/phase11_demo/`)

- **Provider & Model:** `groq` / `allam-2-7b` (`cost_usd: $0.00`).
- **Interrupt & Resume (`req_a_calm`):**
  - Interrupted after `footage_analysis` -> state `PARTIALLY_COMPLETED`.
  - Resumed via `resume_workflow_id` -> state `VERIFIED` (`pipeline_sec: 8.706s`, `prompt_tokens: 352`, `completion_tokens: 175`).
  - AI Plan: `theme="calm"`, `pacing_style="balanced"`, `title_text="Warm Rain"`, `title_color_rgba=[255, 204, 102, 255]`, `color_grade_prompt="warm"`, `particle_count=20`.
  - Output: `renders/phase11_demo/req_a_calm/final_production.mp4` (`1920x1080`, `10.53s`, `has_video=True`, `has_audio=True`).
- **Counterfactual (`req_b_energetic`):**
  - State `VERIFIED` (`pipeline_sec: 8.491s`, `prompt_tokens: 352`, `completion_tokens: 155`).
  - AI Plan: `theme="energetic"`, `pacing_style="energetic"`, `title_text="Rain"`, `title_color_rgba=[255, 255, 255, 255]`, `color_grade_prompt="cooler"`, `particle_count=60`.
  - Output: `renders/phase11_demo/req_b_energetic/final_production.mp4` (`1920x1080`, `10.53s`, `has_video=True`, `has_audio=True`).
- **Causal Diff & Integrity:** `pacing_differs=True`, `title_differs=True`, `color_differs=True`, `source_hashes_identical=True`.

## 4. Automated Tests

- Command: `.venv\Scripts\pytest.exe`
- Result: **73 passed in 73.02s** (0 failed, 0 skipped).
