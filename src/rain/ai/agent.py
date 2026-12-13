"""Controlled, bounded, framework-independent Agent Execution Foundation."""

from __future__ import annotations

import threading
import time
import uuid
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from rain.ai.cortex import ContextSegment, RainCortex
from rain.ai.cost_tracker import CostUsageTracker, UsageRecord
from rain.ai.guardian import ExecutionPolicy, RainGuardian
from rain.ai.providers.base import ChatMessage, InferenceProvider, InferenceRequest
from rain.ai.structured import EditingPlan, extract_json_object
from rain.ai.tools import ToolRegistry


class AgentTaskState(str, Enum):
    """Lifecycle state of a bounded agent execution."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"
    FAILED = "failed"


class AgentRoleConfig(BaseModel):
    """Configurable logical agent role sharing a single inference backend."""

    role_id: str
    name: str
    system_instruction: str
    allowed_tools: list[str] = Field(default_factory=list)


DEFAULT_AGENT_ROLES: dict[str, AgentRoleConfig] = {
    "master_director": AgentRoleConfig(
        role_id="master_director",
        name="Master Director",
        system_instruction=(
            "You are RAIN Master Director. Analyze the user's creative request and project context, "
            "use read-only tools when needed, and return a validated JSON EditingPlan."
        ),
        allowed_tools=[
            "rain.project.settings",
            "rain.timeline.summary",
            "rain.timeline.validate",
            "rain.assets.list",
            "rain.system.hardware",
        ],
    ),
    "footage_analyst": AgentRoleConfig(
        role_id="footage_analyst",
        name="Footage Analyst",
        system_instruction="Inspect approved project media assets and summarize technical metadata.",
        allowed_tools=["rain.assets.list", "rain.assets.metadata", "rain.media.inspect"],
    ),
}


class AgentStepRecord(BaseModel):
    """Single step in an agent execution trace."""

    step: int
    action: str
    detail: str = ""
    latency_ms: float = 0.0


class AgentRequest(BaseModel):
    """Typed request to execute a bounded agent task."""

    request_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    role_id: str = "master_director"
    model_id: str
    user_prompt: str
    project_context: str = ""
    initial_tool_calls: list[dict[str, Any]] = Field(default_factory=list)


class AgentResponse(BaseModel):
    """Typed response from a bounded agent execution."""

    request_id: str
    role_id: str
    state: AgentTaskState
    raw_output: str = ""
    editing_plan: EditingPlan | None = None
    history: list[AgentStepRecord] = Field(default_factory=list)
    error: str = ""
    total_duration_ms: float = 0.0


class ControlledAgentRunner:
    """Executes bounded agent workflows with strict policy, step, retry, and time limits."""

    def __init__(
        self,
        provider: InferenceProvider,
        tool_registry: ToolRegistry,
        *,
        guardian: RainGuardian | None = None,
        cost_tracker: CostUsageTracker | None = None,
        cortex: RainCortex | None = None,
    ) -> None:
        self.provider = provider
        self.tool_registry = tool_registry
        self.guardian = guardian or RainGuardian()
        self.cost_tracker = cost_tracker
        self.cortex = cortex or RainCortex()

    def run(
        self,
        request: AgentRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> AgentResponse:
        start = time.monotonic()
        policy: ExecutionPolicy = self.guardian.policy
        history: list[AgentStepRecord] = []

        # 1. Authorize provider under Guardian zero-cost / privacy policy
        try:
            self.guardian.authorize_provider(self.provider.provider_id, self.provider.capabilities())
        except Exception as exc:
            return AgentResponse(
                request_id=request.request_id,
                role_id=request.role_id,
                state=AgentTaskState.FAILED,
                error=str(exc),
            )

        role = DEFAULT_AGENT_ROLES.get(
            request.role_id,
            AgentRoleConfig(
                role_id=request.role_id,
                name=request.role_id,
                system_instruction="Follow RAIN policies and output valid JSON.",
            ),
        )

        # 2. Execute any pre-requested read-only context tools within step budget
        tool_outputs: list[str] = []
        step_num = 0
        for tc in request.initial_tool_calls:
            if cancel_event is not None and cancel_event.is_set():
                return AgentResponse(
                    request_id=request.request_id,
                    role_id=request.role_id,
                    state=AgentTaskState.CANCELLED,
                    history=history,
                    error="Cancelled during tool execution.",
                )
            if step_num >= policy.max_steps:
                return AgentResponse(
                    request_id=request.request_id,
                    role_id=request.role_id,
                    state=AgentTaskState.FAILED,
                    history=history,
                    error=f"Exceeded max_steps={policy.max_steps}.",
                )
            step_num += 1
            t_name = str(tc.get("tool_name", ""))
            t_args = dict(tc.get("arguments") or {})
            if role.allowed_tools and t_name not in role.allowed_tools:
                history.append(AgentStepRecord(step=step_num, action=f"tool_denied:{t_name}", detail="Not in role allowlist"))
                continue
            res = self.tool_registry.execute(t_name, t_args, guardian=self.guardian)
            history.append(
                AgentStepRecord(
                    step=step_num,
                    action=f"tool:{t_name}",
                    detail="ok" if res.success else res.error,
                    latency_ms=res.duration_ms,
                )
            )
            if res.success:
                tool_outputs.append(f"[{t_name}]: {res.data}")

        # 3. Assemble context via RAIN Cortex
        segments = [
            ContextSegment(name="User Creative Request", priority=100, content=request.user_prompt, is_protected=True),
            ContextSegment(
                name="Zero-Cost & Security Policy",
                priority=95,
                content="Never suggest paid APIs. Mark unsupported future effects explicitly.",
                is_protected=True,
            ),
        ]
        if request.project_context:
            segments.append(ContextSegment(name="Project Summary", priority=80, content=request.project_context))
        if tool_outputs:
            segments.append(ContextSegment(name="Tool Observations", priority=75, content="\n".join(tool_outputs)))

        assembled = self.cortex.assemble(role.system_instruction, segments, token_budget=4096)

        # 4. Bounded inference + schema validation + retry loop
        messages = [ChatMessage(role="user", content=assembled.user_context)]
        last_err = ""
        for attempt in range(policy.max_retries + 1):
            if cancel_event is not None and cancel_event.is_set():
                return AgentResponse(
                    request_id=request.request_id,
                    role_id=request.role_id,
                    state=AgentTaskState.CANCELLED,
                    history=history,
                    error="Cancelled before inference.",
                )
            if time.monotonic() - start > policy.max_execution_seconds:
                return AgentResponse(
                    request_id=request.request_id,
                    role_id=request.role_id,
                    state=AgentTaskState.TIMEOUT,
                    history=history,
                    error=f"Exceeded max_execution_seconds={policy.max_execution_seconds}.",
                )
            if step_num >= policy.max_steps:
                return AgentResponse(
                    request_id=request.request_id,
                    role_id=request.role_id,
                    state=AgentTaskState.FAILED,
                    history=history,
                    error=f"Exceeded max_steps={policy.max_steps}.",
                )
            step_num += 1
            inf_req = InferenceRequest(
                model_id=request.model_id,
                provider_id=self.provider.provider_id,
                system_instruction=assembled.system_prompt,
                messages=messages,
                json_schema=EditingPlan.model_json_schema(),
                timeout_seconds=min(60.0, policy.max_execution_seconds),
            )
            resp = self.provider.generate(inf_req, cancel_event=cancel_event)
            if self.cost_tracker is not None:
                self.cost_tracker.record_usage(
                    UsageRecord(
                        provider_id=resp.provider_id,
                        model_id=resp.model_id,
                        is_local=self.provider.capabilities().is_local,
                        cost_classification=resp.cost_classification,
                        prompt_tokens=resp.usage.prompt_tokens,
                        completion_tokens=resp.usage.completion_tokens,
                        total_tokens=resp.usage.total_tokens,
                        duration_ms=resp.usage.latency_ms,
                    )
                )

            try:
                data = extract_json_object(resp.content)
                plan = EditingPlan.model_validate(data)
                history.append(
                    AgentStepRecord(
                        step=step_num,
                        action="generate_plan",
                        detail=f"Validated plan '{plan.plan_id}' (attempt {attempt + 1})",
                        latency_ms=resp.usage.latency_ms,
                    )
                )
                return AgentResponse(
                    request_id=request.request_id,
                    role_id=request.role_id,
                    state=AgentTaskState.COMPLETED,
                    raw_output=resp.content,
                    editing_plan=plan,
                    history=history,
                    total_duration_ms=round((time.monotonic() - start) * 1000.0, 2),
                )
            except Exception as exc:
                last_err = str(exc)
                history.append(
                    AgentStepRecord(
                        step=step_num,
                        action="validation_retry",
                        detail=last_err[:160],
                        latency_ms=resp.usage.latency_ms,
                    )
                )
                messages.append(ChatMessage(role="assistant", content=resp.content))
                messages.append(
                    ChatMessage(
                        role="user",
                        content=f"Invalid EditingPlan JSON: {last_err}. Return ONLY valid JSON matching EditingPlan.",
                    )
                )

        return AgentResponse(
            request_id=request.request_id,
            role_id=request.role_id,
            state=AgentTaskState.FAILED,
            history=history,
            error=f"Agent failed validation after {policy.max_retries + 1} attempts: {last_err}",
            total_duration_ms=round((time.monotonic() - start) * 1000.0, 2),
        )
