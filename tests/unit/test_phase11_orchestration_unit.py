"""Unit tests for Phase 11 Orchestration (Empty-Output Rejection, Budgeting, DAG, Permissions, Approvals)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from rain.ai.gateway import RainCloudGateway
from rain.ai.providers.base import CostClassification, InferenceRequest, InferenceResponse, UsageMetrics
from rain.core.config import RainSettings
from rain.orchestration.adaptive_budget import compute_adaptive_token_budget, extract_and_validate_json
from rain.orchestration.agent_registry import AgentRegistry
from rain.orchestration.approval_manager import ApprovalManager
from rain.orchestration.checkpoint_manager import CheckpointManager
from rain.orchestration.schemas import (
    AgentTask,
    ApprovalRequest,
    ProductionPlan,
    TaskDependency,
    WorkflowCheckpoint,
    WorkflowGraph,
)
from rain.orchestration.task_graph import get_ready_tasks, validate_workflow_graph


def test_agent_permissions_dag_budget_and_approvals(tmp_path: Path) -> None:
    reg = AgentRegistry()
    assert reg.authorize_tool_permission("creative_director", "EXTERNAL_INFERENCE") is True
    assert reg.authorize_tool_permission("footage_analyst", "EXTERNAL_INFERENCE") is False
    assert reg.authorize_tool_permission("render_agent", "DESTRUCTIVE_OPERATION") is False

    b_reason = compute_adaptive_token_budget(schema_complexity="medium", is_reasoning_model=True, retry_attempt=0)
    b_retry = compute_adaptive_token_budget(schema_complexity="medium", is_reasoning_model=True, retry_attempt=1)
    assert b_reason["max_tokens"] >= 1600 and b_retry["max_tokens"] > b_reason["max_tokens"]

    with pytest.raises(ValueError):
        extract_and_validate_json("", ProductionPlan)
    parsed = extract_and_validate_json('```json\n{"theme": "Calm"}\n```', ProductionPlan)
    assert parsed.theme == "Calm"

    # DAG cycle detection
    g = WorkflowGraph(
        project_id="p1",
        tasks=[
            AgentTask(task_id="a", workflow_id="w", project_id="p1", agent_role="supervisor", task_kind="k"),
            AgentTask(task_id="b", workflow_id="w", project_id="p1", agent_role="supervisor", task_kind="k", dependencies=[TaskDependency(upstream_task_id="a")]),
        ],
    )
    assert not validate_workflow_graph(g)
    assert [t.task_id for t in get_ready_tasks(g, set())] == ["a"]
    g.tasks[0].dependencies.append(TaskDependency(upstream_task_id="b"))
    assert validate_workflow_graph(g)

    # Approval gate blocks PAID_SERVICE
    am = ApprovalManager()
    ar = am.request_approval(ApprovalRequest(operation="PAID_SERVICE", reason="test", scope="none"))
    with pytest.raises(PermissionError):
        am.decide(ar.approval_id, True)
    assert am.is_approved(ar.approval_id) is False

    cm = CheckpointManager(tmp_path / "orch.db")
    cm.save_checkpoint(WorkflowCheckpoint(workflow_id="w1", project_id="p1", state="RUNNING", completed_task_ids=["t1"]))
    assert cm.load_checkpoint("w1").completed_task_ids == ["t1"]


def test_gateway_rejects_empty_visible_output_and_fails_over(tmp_path: Path) -> None:
    settings = RainSettings(workspace_root=tmp_path, allow_cloud_inference=True, ai_mode="FREE_ONLY")
    gw = RainCloudGateway(settings=settings)

    empty_prov = MagicMock()
    empty_prov.has_api_key = True
    empty_prov.last_rate_limit = None
    empty_prov.generate.return_value = InferenceResponse(
        model_id="reasoning-empty",
        provider_id="openrouter",
        content="",
        usage=UsageMetrics(prompt_tokens=60, completion_tokens=200, reasoning_tokens=200, total_tokens=260),
        cost_classification=CostClassification.FREE_TIER_VERIFIED,
        finish_reason="length",
    )

    good_prov = MagicMock()
    good_prov.has_api_key = True
    good_prov.last_rate_limit = None
    good_prov.generate.return_value = InferenceResponse(
        model_id="llama-good",
        provider_id="groq",
        content='{"theme": "Warm Gold"}',
        usage=UsageMetrics(prompt_tokens=60, completion_tokens=40, total_tokens=100),
        cost_classification=CostClassification.FREE_TIER_VERIFIED,
        finish_reason="stop",
    )
    gw.providers = {"openrouter": empty_prov, "groq": good_prov}

    res = gw.execute_with_failover(
        [("openrouter", "reasoning-empty"), ("groq", "llama-good")],
        InferenceRequest(model_id="reasoning-empty", prompt="Plan"),
        project_id="p1",
    )
    assert res.response.content == '{"theme": "Warm Gold"}'
    assert res.attempts[0].success is False
    assert "Empty visible output" in res.attempts[0].error
