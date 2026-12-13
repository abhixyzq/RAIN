"""Versioned Pydantic v2 Schemas for RAIN Quality Control & Self-Correction (Phase 12)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

DefectSeverity = Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
DefectCategory = Literal[
    "VIDEO_TECHNICAL",
    "VIDEO_TEMPORAL",
    "COLOR",
    "AUDIO",
    "SYNCHRONIZATION",
    "TYPOGRAPHY",
    "MOTION",
    "TRACKING",
    "MASKING",
    "TIMELINE",
    "BRAND",
    "USER_REQUIREMENT",
    "ASSET_PROVENANCE",
    "SECURITY",
    "RESOURCE",
]
EvidenceSource = Literal["MEASURED", "HEURISTIC", "AI_INFERRED", "USER_REPORTED", "UNVERIFIED"]
RequirementPriority = Literal["MANDATORY", "PREFERENCE", "INFERRED", "OPTIONAL"]
RequirementStatus = Literal["SATISFIED", "PARTIALLY_SATISFIED", "FAILED", "BLOCKED", "UNVERIFIED", "NOT_APPLICABLE"]


class QualityThreshold(BaseModel):
    """Configurable threshold for a quality metric."""

    metric_name: str
    min_value: float | None = None
    max_value: float | None = None
    target_value: float | None = None
    tolerance: float = 0.0


class QualityProfile(BaseModel):
    """Category-specific quality thresholds (avoids imposing one aesthetic standard)."""

    profile_id: str = "product_ad"
    duration_tolerance_sec: float = 1.5
    target_lufs: float = -14.0
    lufs_tolerance: float = 2.5
    max_peak_dbfs: float = -0.3
    max_black_frame_ratio: float = 0.15
    max_frozen_frame_ratio: float = 0.45
    min_sharpness_laplacian: float = 12.0
    safe_margin_ratio: float = 0.05
    allow_auto_repair: bool = True


class QualityEvidence(BaseModel):
    """Objective or heuristic evidence backing a defect or assessment."""

    source: EvidenceSource
    asset_or_ref: str
    timestamps_sec: list[float] = Field(default_factory=list)
    measured_value: Any = None
    expected_value: Any = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class QualityMetric(BaseModel):
    """Measured or heuristic metric entry."""

    name: str
    value: float
    unit: str = ""
    source: EvidenceSource = "MEASURED"
    passed: bool = True


class QualityDefect(BaseModel):
    """Detected quality defect with evidence and repairability metadata."""

    defect_id: str = Field(default_factory=lambda: f"def_{uuid.uuid4().hex[:8]}")
    category: DefectCategory
    severity: DefectSeverity
    summary: str
    evidence: QualityEvidence
    auto_repairable: bool = False
    suggested_operations: list[str] = Field(default_factory=list)
    verification_status: Literal["VERIFIED", "UNVERIFIED"] = "VERIFIED"


class RequirementAssessment(BaseModel):
    """Evaluates whether an explicit user requirement was satisfied."""

    requirement_id: str
    description: str
    priority: RequirementPriority
    status: RequirementStatus
    evidence: QualityEvidence


class QualityScorecard(BaseModel):
    """Explainable multidimensional scorecard (never overrides critical failures)."""

    technical_compliance: float = Field(ge=0.0, le=100.0)
    visual_consistency: float = Field(ge=0.0, le=100.0)
    audio_compliance: float = Field(ge=0.0, le=100.0)
    requirement_satisfaction: float = Field(ge=0.0, le=100.0)
    overall_score: float = Field(ge=0.0, le=100.0)
    mandatory_passed: bool
    missing_evidence: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class QualityInspectionRequest(BaseModel):
    """Input specification for RAINInspector."""

    project_id: str
    output_path: str
    profile_id: str = "product_ad"
    expected_width: int | None = None
    expected_height: int | None = None
    expected_duration_sec: float | None = None
    require_audio: bool = True
    safe_area_boxes: list[tuple[float, float, float, float]] = Field(default_factory=list)  # (x,y,w,h) in normalized [0..1]


class QualityInspectionResult(BaseModel):
    """Complete deterministic inspection result for a rendered artifact."""

    inspection_id: str = Field(default_factory=lambda: f"insp_{uuid.uuid4().hex[:10]}")
    project_id: str
    output_path: str
    metrics: list[QualityMetric] = Field(default_factory=list)
    defects: list[QualityDefect] = Field(default_factory=list)
    requirements: list[RequirementAssessment] = Field(default_factory=list)
    scorecard: QualityScorecard
    passed_mandatory_gates: bool
    latency_seconds: float = 0.0


class RepairOperation(BaseModel):
    """Typed, validated repair action (never arbitrary shell/Python)."""

    op_id: str = Field(default_factory=lambda: f"rop_{uuid.uuid4().hex[:8]}")
    target_defect_id: str
    action_type: Literal[
        "normalize_audio_loudness",
        "attenuate_audio_gain",
        "clamp_text_to_safe_area",
        "fix_export_resolution",
        "close_timeline_gaps",
        "smooth_tracking_jitter",
    ]
    parameters: dict[str, Any] = Field(default_factory=dict)


class RepairRecommendation(BaseModel):
    """AI or deterministic repair recommendation."""

    defect_id: str
    rationale: str
    origin: Literal["DETERMINISTIC_MEASUREMENT", "AI_TEXT_REVIEW", "AI_MULTIMODAL_REVIEW", "USER_FEEDBACK"]
    operations: list[RepairOperation] = Field(default_factory=list)


class RepairPlan(BaseModel):
    """Validated bounded repair plan."""

    plan_id: str = Field(default_factory=lambda: f"rplan_{uuid.uuid4().hex[:8]}")
    project_id: str
    recommendations: list[RepairRecommendation] = Field(default_factory=list)
    estimated_cost_usd: float = 0.0


class RepairResult(BaseModel):
    """Outcome of executing a RepairPlan."""

    plan_id: str
    applied_operations: list[str] = Field(default_factory=list)
    repaired_output_path: str | None = None
    accepted: bool = False
    regression_detected: bool = False
    rollback_performed: bool = False
    reason: str = ""


class QualityRegression(BaseModel):
    """Regression check between pre-repair and post-repair inspections."""

    regressed: bool
    reasons: list[str] = Field(default_factory=list)


class QualityComparison(BaseModel):
    """Comparison between two candidate outputs."""

    winner_path: str
    candidate_a_score: float
    candidate_b_score: float
    rationale: str


class RefinementIteration(BaseModel):
    """Single bounded self-correction iteration record."""

    iteration: int
    before_score: float
    after_score: float | None = None
    defects_before: int
    defects_after: int | None = None
    accepted: bool = False
    stop_reason: str = ""


class UserFeedback(BaseModel):
    """Project-scoped structured user feedback."""

    feedback_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:10])
    project_id: str
    approved: bool | None = None
    notes: str = ""
    created_at_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class FinalQualityReport(BaseModel):
    """Persisted quality history & final verification bundle."""

    project_id: str
    initial_inspection: QualityInspectionResult
    final_inspection: QualityInspectionResult
    iterations: list[RefinementIteration] = Field(default_factory=list)
    ai_review_used: bool = False
    ai_review_origin: str = "UNVERIFIED"
    multimodal_review_status: Literal["VERIFIED", "BLOCKED", "UNVERIFIED"] = "BLOCKED"
    verified: bool = False
