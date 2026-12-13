# Structured AI Reliability (`rain.ai.gateway`, `rain.orchestration.adaptive_budget`)

- `RainCloudGateway.execute_with_failover` rejects empty visible output (`not resp.content.strip() and not resp.tool_calls`), prevents caching empty responses, and fails over to the next free candidate.
- `extract_and_validate_json` parses raw or fenced JSON into validated Pydantic `ProductionPlan` models.
