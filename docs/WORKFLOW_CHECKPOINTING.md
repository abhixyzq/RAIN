# Workflow Checkpointing (`rain.orchestration.checkpoint_manager`)

`CheckpointManager` persists `WorkflowCheckpoint` and `ProductionManifest` in SQLite at every stage boundary (`footage_analysis`, `ai_creative_planning`, `audio_generation`, `motion_overlay`, `timeline_and_render`, `quality_verification`).
