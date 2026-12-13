"""Versioned Pydantic v2 Schemas for RAIN Autonomous Orchestration (Phase 11)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

DecisionOrigin = Literal[
    "AI_GENERATED",
    "AI_REVIEWED",
    "DETERMINISTIC",
    "USER_PROVIDED",
    "CACHED",
    "PROCEDURAL",
    "FALLBACK",
    "UNVERIFIED",
]

PermissionLevel = Literal[
    "READ_ONLY",
    "PROJECT_WRITE",
    "GENERATE_ASSET",
    "RENDER_OUTPUT",
    "EXTERNAL_INFERENCE",
    "EXTERNAL_MEDIA_TRANSFER",
    "SYSTEM_INSTALL",
    "DESTRUCTIVE_OPERATION",
]

WorkflowState = Literal[
    "CREATED",
    "PLANNING",
    "VALIDATING",
    "READY",
    "QUEUED",
    "RUNNING",
    "AWAITING_APPROVAL",
    "PARTIALLY_COMPLETED",
    "QUOTA_BLOCKED",
    "RESOURCE_BLOCKED",
    "FAILED",
    "CANCELLED",
    "COMPLETED",
    "VERIFIED",
]


class ProductionObjective(BaseModel):
    """Structured user production goal."""

    prompt: str
    target_duration_seconds: float = Field(default=26.0, gt=0.0, le=300.0)
    target_width: int = Field(default=1920, gt=0)
    target_height: int = Field(default=1080, gt=0)
    fps: int = Field(default=15, gt=0)


class ProductionConstraints(BaseModel):
    """Strict zero-cost, privacy, and resource bounds."""

    allow_paid: bool = False
    allow_external_media_upload: bool = False
    max_ai_retries: int = Field(default=2, ge=0, le=5)
    require_ai_planning: bool = True


class ProductionRequest(BaseModel):
    """Top-level autonomous production request."""

    request_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    project_id: str
    project_dir: str
    source_video_paths: list[str] = Field(default_factory=list)
    objective: ProductionObjective
    constraints: ProductionConstraints = Field(default_factory=ProductionConstraints)


class AgentCapability(BaseModel):
    """Capability descriptor for a logical agent role."""

    name: str
    requires_llm: bool = False


class AgentDefinition(BaseModel):
    """Logical agent role with strict permission scope."""

    role_id: str
    display_name: str
    purpose: str
    allowed_permissions: list[PermissionLevel] = Field(default_factory=list)
    allowed_tools: list[str] = Field(default_factory=list)
    capabilities: list[AgentCapability] = Field(default_factory=list)
    verification_rule: str = ""


class TaskDependency(BaseModel):
    """Directed edge in a WorkflowGraph."""

    upstream_task_id: str
    required: bool = True


class ExecutionBudget(BaseModel):
    """Resource and token bounds for a single task."""

    max_tokens: int = 800
    max_retries: int = 2
    timeout_seconds: float = 60.0


class AgentTask(BaseModel):
    """Single node inside an executable WorkflowGraph."""

    task_id: str
    workflow_id: str
    project_id: str
    agent_role: str
    task_kind: str
    required_permission: PermissionLevel = "READ_ONLY"
    dependencies: list[TaskDependency] = Field(default_factory=list)
    inputs: dict[str, Any] = Field(default_factory=dict)
    expected_outputs: list[str] = Field(default_factory=list)
    budget: ExecutionBudget = Field(default_factory=ExecutionBudget)
    status: Literal["PENDING", "RUNNING", "COMPLETED", "FAILED", "BLOCKED", "SKIPPED", "CANCELLED"] = "PENDING"
    idempotency_key: str = ""


class TaskResult(BaseModel):
    """Structured result emitted by a task."""

    task_id: str
    success: bool
    outputs: dict[str, Any] = Field(default_factory=dict)
    decision_origin: DecisionOrigin = "DETERMINISTIC"
    duration_seconds: float = 0.0
    error: str | None = None


class WorkflowGraph(BaseModel):
    """Directed acyclic task graph."""

    workflow_id: str = Field(default_factory=lambda: f"wf_{uuid.uuid4().hex[:10]}")
    project_id: str
    tasks: list[AgentTask] = Field(default_factory=list)


class WorkflowCheckpoint(BaseModel):
    """Persisted checkpoint for interruption & resume recovery."""

    workflow_id: str
    project_id: str
    state: WorkflowState
    completed_task_ids: list[str] = Field(default_factory=list)
    pending_task_ids: list[str] = Field(default_factory=list)
    failed_task_ids: list[str] = Field(default_factory=list)
    task_outputs: dict[str, dict[str, Any]] = Field(default_factory=dict)
    artifact_hashes: dict[str, str] = Field(default_factory=dict)
    updated_at_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class WorkflowEvent(BaseModel):
    """Structured event emitted on the ProductionEventBus."""

    event_type: str
    workflow_id: str
    task_id: str | None = None
    message: str
    timestamp_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ApprovalRequest(BaseModel):
    """Scoped human approval gate request."""

    approval_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:10])
    operation: Literal["MODEL_DOWNLOAD", "SYSTEM_INSTALL", "EXTERNAL_MEDIA_TRANSFER", "DESTRUCTIVE_OPERATION", "PAID_SERVICE"]
    reason: str
    scope: str
    cost_classification: str = "ZERO_LOCAL"


class ApprovalDecision(BaseModel):
    """User decision on an ApprovalRequest."""

    approval_id: str
    approved: bool
    decided_by: str = "user"


class RecoveryAction(BaseModel):
    """Recorded failure recovery step."""

    task_id: str
    reason: str
    action: Literal["retry", "bump_token_budget", "failover_model", "pause_workflow", "cancel"]
    succeeded: bool = False


class ProductionPlan(BaseModel):
    """Validated AI-generated structured creative & technical production plan."""

    theme: str
    pacing_style: Literal["calm", "balanced", "energetic"] = "balanced"
    shot_order_indices: list[int] = Field(default_factory=lambda: [0])
    shot_duration_sec: float = Field(default=6.5, ge=1.0, le=20.0)
    title_text: str = "RAIN STUDIO"
    title_color_rgba: tuple[int, int, int, int] = (255, 255, 255, 255)
    color_grade_prompt: str = "Warm cinematic highlights with cool shadows"
    transition_type: Literal["crossfade", "wipe", "fade"] = "crossfade"
    particle_count: int = Field(default=24, ge=0, le=200)
    music_gain_db: float = Field(default=-8.0, ge=-24.0, le=0.0)
    closing_text: str = "Imagine. Instruct. Create."


class DecisionRecord(BaseModel):
    """Causal provenance linking AI output to rendered timeline/composition properties."""

    parameter: str
    value: Any
    origin: DecisionOrigin
    provider_id: str | None = None
    model_id: str | None = None
    target_artifact: str = ""


class ArtifactReference(BaseModel):
    """Tracked output artifact with SHA-256 hash."""

    name: str
    file_path: str
    sha256: str
    origin: DecisionOrigin


class ProductionVerificationReport(BaseModel):
    """Objective post-render verification."""

    valid: bool
    output_path: str
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None
    has_video: bool = False
    has_audio: bool = False
    source_integrity_preserved: bool = False
    issues: list[str] = Field(default_factory=list)


class ProductionManifest(BaseModel):
    """Complete end-to-end production traceability manifest."""

    workflow_id: str
    project_id: str
    objective_prompt: str
    state: WorkflowState
    provider_id: str | None = None
    model_id: str | None = None
    api_requests: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    reported_cost_usd: float = 0.0
    plan: ProductionPlan | None = None
    decisions: list[DecisionRecord] = Field(default_factory=list)
    artifacts: list[ArtifactReference] = Field(default_factory=list)
    events: list[WorkflowEvent] = Field(default_factory=list)
    verification: ProductionVerificationReport | None = None
