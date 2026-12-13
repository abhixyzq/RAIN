# Dynamic Task Planning (`rain.orchestration.supervisor.build_workflow_graph`)

Converts `ProductionRequest` into an executable 6-node DAG with typed inputs, `ExecutionBudget`s, and permission scopes, skipping unsupported operations (e.g., neural TTS/Blender remain blocked).
