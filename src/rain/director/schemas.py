"""Versioned, strongly typed schemas for RAIN Creative Director (Phase 05)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field

from rain.ai.structured import EditingPlan, ValidationResult
from rain.vision.text_analyzer import BrandProfile

DIRECTOR_SCHEMA_VERSION = "1.0.0"


class CreativeBrief(BaseModel):
    """Distinguishes explicit requirements, user preferences, AI suggestions, and unsupported requests."""

    schema_version: str = DIRECTOR_SCHEMA_VERSION
    brief_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    raw_prompt: str
    detected_languages: list[str] = Field(default_factory=lambda: ["en"])
    primary_objective: str
    intended_audience: str = "general"
    genre: str = "visual_storytelling"
    target_platform: str = "general"
    target_duration_seconds: float | None = None
    aspect_ratio: str = "16:9"
    visual_style: str = "cinematic"
    emotional_tone: str = "engaging"
    pacing_preference: Literal["slow", "moderate", "dynamic", "fast"] = "dynamic"
    music_preference: str | None = None
    voice_preference: str | None = None
    typography_preference: str | None = None
    transition_preference: str | None = None
    color_preference: str | None = None
    explicit_requirements: list[str] = Field(default_factory=list)
    user_preferences: list[str] = Field(default_factory=list)
    ai_inferred_suggestions: list[str] = Field(default_factory=list)
    technical_constraints: list[str] = Field(default_factory=list)
    unsupported_requirements: list[str] = Field(default_factory=list)
    prohibited_content: list[str] = Field(default_factory=list)
    allow_external_assets: bool = False


class CreativeStrategy(BaseModel):
    """Adaptable creative approach grounded in available project assets."""

    strategy_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    concept: str
    narrative_structure: str
    opening_hook: str
    visual_progression: str
    pacing_strategy: str
    shot_selection_strategy: str
    emotional_progression: str
    audio_direction: str
    typography_direction: str
    color_direction: str
    closing_approach: str
    expected_duration_seconds: float
    required_asset_ids: list[str] = Field(default_factory=list)
    missing_assets: list[str] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)
    feasibility_score: float = Field(default=0.0, ge=0.0, le=1.0)
    ranking_reasons: list[str] = Field(default_factory=list)


class ScriptScene(BaseModel):
    """Single structured scene in a multilingual script."""

    scene_id: str
    narration_text: str = ""
    language: str = "en"
    dialogue_reference: str = ""
    on_screen_text: str = ""
    visual_direction: str = ""
    estimated_speaking_seconds: float = Field(default=0.0, ge=0.0)
    emotional_direction: str = "neutral"
    pronunciation_notes: str = ""


class ScriptDocument(BaseModel):
    """Structured script prepared for future RAIN Voice integration."""

    schema_version: str = DIRECTOR_SCHEMA_VERSION
    script_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    language: str = "en"
    scenes: list[ScriptScene] = Field(default_factory=list)
    total_estimated_seconds: float = 0.0
    timing_disclaimer: str = (
        "Speaking durations are word-count estimates only; exact timing requires RAIN Voice TTS synthesis."
    )


class StoryboardScene(BaseModel):
    """Grounded storyboard scene referencing real asset IDs and source/timeline timestamps."""

    scene_id: str
    narrative_objective: str
    source_asset_id: str
    source_start_seconds: float = Field(ge=0.0)
    source_end_seconds: float = Field(gt=0.0)
    timeline_start_seconds: float = Field(ge=0.0)
    timeline_end_seconds: float = Field(gt=0.0)
    shot_description: str
    visual_direction: str
    camera_framing: str = "unknown"
    narration_reference: str = ""
    on_screen_text: str = ""
    audio_direction: str = ""
    transition_requirement: str = "cut"
    effect_requirements: list[str] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)
    thumbnail_path: str | None = None
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)
    uncertainty_notes: str = ""


class Storyboard(BaseModel):
    """Complete grounded storyboard exportable to JSON, Markdown, and HTML."""

    schema_version: str = DIRECTOR_SCHEMA_VERSION
    storyboard_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str
    title: str
    total_duration_seconds: float
    scenes: list[StoryboardScene] = Field(default_factory=list)
    semantic_disclosure: str = ""


class PacingRecommendation(BaseModel):
    """Pacing plan & duration feasibility options."""

    genre_pacing: str
    target_duration_seconds: float | None = None
    available_footage_seconds: float
    planned_duration_seconds: float
    cuts_per_minute: float
    duration_feasible: bool
    alternatives_if_shortfall: list[str] = Field(default_factory=list)


class ContinuityIssue(BaseModel):
    """Measured or inferred visual/audio continuity observation."""

    between_scenes: tuple[str, str]
    kind: str
    is_measured: bool
    severity: Literal["info", "warning"] = "info"
    description: str
    recommended_transition: str = "cut"


class ContinuityReport(BaseModel):
    """Continuity evaluation across storyboard scenes."""

    issues: list[ContinuityIssue] = Field(default_factory=list)
    intentionally_discontinuous: bool = False


class AestheticDirection(BaseModel):
    """Separates creative recommendations from renderer-executable operations."""

    color_palette: str = "natural"
    contrast_mood: str = "balanced"
    saturation_mood: str = "natural"
    typography_style: str = "clean_modern"
    transition_style: str = "cut"
    executable_operations: list[str] = Field(default_factory=list)
    recommended_future_effects: list[str] = Field(default_factory=list)


class CompiledOperationStatus(str, Enum):
    """Capability-aware classification of each planned editing operation."""

    EXECUTABLE = "EXECUTABLE"
    REQUIRES_APPROVAL = "REQUIRES_APPROVAL"
    UNSUPPORTED = "UNSUPPORTED"
    MISSING_ASSET = "MISSING_ASSET"
    INVALID_PARAMETERS = "INVALID_PARAMETERS"
    DEPENDENCY_BLOCKED = "DEPENDENCY_BLOCKED"
    HARDWARE_BLOCKED = "HARDWARE_BLOCKED"
    PRIVACY_BLOCKED = "PRIVACY_BLOCKED"
    QUOTA_BLOCKED = "QUOTA_BLOCKED"


class CompiledStepResult(BaseModel):
    """Compilation classification for a single editing instruction."""

    step_index: int
    operation: str
    target_id: str = ""
    status: CompiledOperationStatus
    reason: str = ""
    canonical_action: str | None = None


class CapabilityCompiledPlan(BaseModel):
    """Separates complete creative plan from executable production plan & disclosures."""

    plan_id: str
    all_steps: list[CompiledStepResult] = Field(default_factory=list)
    executable_steps: list[CompiledStepResult] = Field(default_factory=list)
    pending_advanced_operations: list[CompiledStepResult] = Field(default_factory=list)
    missing_assets: list[str] = Field(default_factory=list)
    technical_limitations: list[str] = Field(default_factory=list)
    user_disclosures: list[str] = Field(default_factory=list)
    fully_executable: bool = True


class ExecutionReport(BaseModel):
    """End-to-end controlled execution result."""

    execution_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str
    dry_run: bool = False
    timeline_valid: bool = False
    compiled_plan: CapabilityCompiledPlan
    executed_operations_count: int = 0
    rendered_output_path: str | None = None
    otio_export_path: str | None = None
    render_duration_seconds: float | None = None
    encoder_used: str | None = None
    partial_preview_authorized: bool = False
    warnings: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class CriticAssessment(BaseModel):
    """Layered review separating deterministic checks, heuristics, and AI judgment."""

    deterministic_validation: ValidationResult
    requirement_satisfaction_notes: list[str] = Field(default_factory=list)
    heuristic_continuity_notes: list[str] = Field(default_factory=list)
    ai_creative_notes: list[str] = Field(default_factory=list)
    unverified_visual_notes: list[str] = Field(default_factory=list)
    approved: bool = False
    blocker_reasons: list[str] = Field(default_factory=list)
