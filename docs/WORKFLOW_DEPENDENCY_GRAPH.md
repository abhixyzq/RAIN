# Workflow Dependency Graph (`rain.orchestration.task_graph`)

`validate_workflow_graph` enforces DAG acyclicity and valid upstream references via Kahn's topological sort; `get_ready_tasks` schedules parallel branches (`audio_generation` + `motion_overlay`) once `ai_creative_planning` completes.
