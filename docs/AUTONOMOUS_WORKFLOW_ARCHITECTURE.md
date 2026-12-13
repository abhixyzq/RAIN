# RAIN Autonomous Workflow Architecture (`rain.orchestration`) — v0.11.0

`rain.orchestration` coordinates stateful multi-agent video production across `RainSupervisor`, `AgentRegistry`, `task_graph` (DAG validation & topological scheduling), `AdaptiveTokenBudgeter`, `CheckpointManager` (SQLite), `ApprovalManager`, and `ProductionManifest` with causal `DecisionRecord` provenance.
