# Agent Permissions (`rain.orchestration.agent_registry`)

Each role is restricted to explicit `PermissionLevel`s (`READ_ONLY`, `PROJECT_WRITE`, `GENERATE_ASSET`, `RENDER_OUTPUT`, `EXTERNAL_INFERENCE`, etc.); `footage_analyst` and `render_agent` cannot perform `EXTERNAL_INFERENCE` or `DESTRUCTIVE_OPERATION`.
