# RAIN — Controlled Execution Engine

`rain.director.execution_engine.execute_editing_plan` executes the full pipeline (`Compile -> Validate -> Save -> OTIO Export -> FFmpeg Render -> FFprobe Verify`) with `dry_run`, `allow_partial_preview` gating, and automatic state rollback on failure.
