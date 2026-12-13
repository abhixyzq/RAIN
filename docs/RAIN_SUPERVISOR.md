# RAIN Supervisor (`rain.orchestration.supervisor`)

`RainSupervisor.execute_production` builds a `WorkflowGraph`, runs `footage_analysis`, `ai_creative_planning`, `audio_generation`, `motion_overlay`, `timeline_and_render`, and `quality_verification`, persisting checkpoints after each task and verifying source-media SHA-256 integrity.
