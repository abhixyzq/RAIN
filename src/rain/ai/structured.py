"""RAIN Structured Intelligence: validated creative/editing schemas and bounded JSON repair."""

from __future__ import annotations

import json
import re
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, Field, ValidationError

from rain.ai.providers.base import ChatMessage, InferenceProvider, InferenceRequest

T = TypeVar("T", bound=BaseModel)

_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


class StructuredOutputError(ValueError):
    """Raised when AI output fails schema validation after bounded repair attempts."""


class StylePreferences(BaseModel):
    """Desired visual, pacing, and audio style."""

    tone: str = "cinematic"
    pacing: Literal["slow", "moderate", "energetic", "dynamic"] = "moderate"
    color_mood: str = "natural"
    typography_style: str = "clean_modern"
    music_style: str = "ambient"


class CreativeConstraints(BaseModel):
    """Explicit constraints that must be respected during planning."""

    local_only: bool = True
    zero_cost_only: bool = True
    use_only_user_footage: bool = True
    target_duration_seconds: float | None = None
    required_languages: list[str] = Field(default_factory=lambda: ["en"])
    forbidden_operations: list[str] = Field(default_factory=list)


class MediaRequirements(BaseModel):
    """Media assets and audio/narration needs."""

    needs_b_roll: bool = False
    needs_narration: bool = False
    narration_language: str | None = None
    needs_subtitles: bool = False
    needs_music: bool = False


class CreativeIntent(BaseModel):
    """Validated structured extraction of user's natural-language creative request."""

    goal: str
    domain: str = "general"
    style: StylePreferences = Field(default_factory=StylePreferences)
    constraints: CreativeConstraints = Field(default_factory=CreativeConstraints)
    media_requirements: MediaRequirements = Field(default_factory=MediaRequirements)
    requested_unsupported_features: list[str] = Field(default_factory=list)


class ProjectUnderstanding(BaseModel):
    """Structured summary of the current project state and available assets."""

    project_id: str
    project_name: str
    available_video_count: int = 0
    available_audio_count: int = 0
    total_timeline_duration_seconds: float = 0.0
    readiness_notes: list[str] = Field(default_factory=list)


class EditingObjective(BaseModel):
    """Concrete, measurable editing objective."""

    objective_id: str
    description: str
    priority: int = Field(default=1, ge=1, le=5)


class EditingInstruction(BaseModel):
    """Single validated editing step referencing RAIN timeline/media operations."""

    step_index: int = Field(ge=1)
    operation: Literal[
        "inspect_media",
        "add_clip",
        "trim_clip",
        "split_clip",
        "reorder_clips",
        "set_volume",
        "add_fade",
        "add_marker",
        "validate_timeline",
        "unsupported_future_step",
    ]
    target_id: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)
    supported_in_current_phase: bool = True
    notes: str = ""


class EditingPlan(BaseModel):
    """Validated structured editing plan produced by RAIN intelligence."""

    plan_id: str
    intent: CreativeIntent
    objectives: list[EditingObjective] = Field(default_factory=list)
    instructions: list[EditingInstruction] = Field(default_factory=list)
    unsupported_requests: list[str] = Field(default_factory=list)
    requires_user_approval: bool = True


class ToolCallRequest(BaseModel):
    """Validated request to invoke a registered RAIN tool."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolCallResult(BaseModel):
    """Structured output returned by a RAIN tool invocation."""

    tool_name: str
    success: bool
    data: dict[str, Any] = Field(default_factory=dict)
    error: str = ""
    duration_ms: float = 0.0


class ValidationResult(BaseModel):
    """Validation report for an editing plan or structured output."""

    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class RevisionRequest(BaseModel):
    """User-feedback-driven selective revision request."""

    target_plan_id: str
    feedback: str
    preserve_locked_tracks: bool = True


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Extract a JSON object from raw LLM output or fenced ```json blocks."""
    stripped = raw_text.strip()
    match = _JSON_BLOCK_RE.search(stripped)
    candidate = match.group(1) if match else stripped

    if not candidate.startswith("{"):
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start != -1 and end > start:
            candidate = candidate[start : end + 1]

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise StructuredOutputError(f"Failed to parse JSON from model output: {exc}") from exc

    if not isinstance(parsed, dict):
        raise StructuredOutputError("Extracted JSON root must be an object.")
    return parsed


def validate_structured_output(raw_text: str, schema_cls: type[T]) -> T:
    """Parse and validate raw text against a Pydantic schema."""
    data = extract_json_object(raw_text)
    try:
        return schema_cls.model_validate(data)
    except ValidationError as exc:
        raise StructuredOutputError(f"Schema validation failed for {schema_cls.__name__}: {exc}") from exc


def generate_structured_with_repair(
    provider: InferenceProvider,
    request: InferenceRequest,
    schema_cls: type[T],
    *,
    max_repairs: int = 2,
) -> T:
    """Invoke provider with JSON schema and perform bounded repair retries on validation failure."""
    req = request.model_copy(deep=True)
    req.json_schema = schema_cls.model_json_schema()

    last_error = ""
    messages = list(req.messages)
    if not messages and req.prompt:
        messages = [ChatMessage(role="user", content=req.prompt)]

    for attempt in range(max_repairs + 1):
        req.messages = messages
        resp = provider.generate(req)
        try:
            return validate_structured_output(resp.content, schema_cls)
        except StructuredOutputError as exc:
            last_error = str(exc)
            if attempt >= max_repairs:
                break
            messages.append(ChatMessage(role="assistant", content=resp.content))
            messages.append(
                ChatMessage(
                    role="user",
                    content=(
                        f"Your JSON output failed schema validation: {last_error}. "
                        f"Return ONLY a valid JSON object matching {schema_cls.__name__}."
                    ),
                )
            )

    raise StructuredOutputError(
        f"Structured output failed after {max_repairs + 1} attempts: {last_error}"
    )


def build_asset_alias_map(project: Any) -> tuple[dict[str, str], set[str]]:
    """Build strict alias/ID/unique-basename -> canonical asset_id lookup table."""
    mapping: dict[str, str] = {}
    basename_counts: dict[str, int] = {}
    for ref in project.media_references:
        bname = ref.file_path.replace("\\", "/").rsplit("/", 1)[-1].lower()
        basename_counts[bname] = basename_counts.get(bname, 0) + 1

    ambiguous: set[str] = {b for b, cnt in basename_counts.items() if cnt > 1}

    for idx, ref in enumerate(project.media_references, start=1):
        alias = f"A{idx}"
        mapping[alias] = ref.asset_id
        mapping[alias.lower()] = ref.asset_id
        mapping[ref.asset_id] = ref.asset_id
        mapping[ref.file_path] = ref.asset_id
        bname = ref.file_path.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if bname not in ambiguous:
            mapping[bname] = ref.asset_id

    return mapping, ambiguous


def resolve_plan_asset_references(plan: EditingPlan, project: Any) -> tuple[EditingPlan, list[str]]:
    """Resolve model-friendly aliases (A1, unique basename) to canonical asset_id without silent substitution."""
    resolved_plan = plan.model_copy(deep=True)
    alias_map, ambiguous = build_asset_alias_map(project)
    tl_clip_ids = {c.id for t in project.get_active_timeline().tracks for c in t.clips}
    resolution_errors: list[str] = []

    for instr in resolved_plan.instructions:
        if instr.operation in {"add_clip", "trim_clip", "split_clip"} and instr.target_id:
            raw_target = instr.target_id.strip()
            if raw_target in tl_clip_ids:
                continue
            if raw_target.lower() in ambiguous:
                resolution_errors.append(
                    f"Step {instr.step_index} target_id '{raw_target}' is ambiguous across multiple assets; use alias A1..An or asset_id."
                )
                continue
            canonical = alias_map.get(raw_target) or alias_map.get(raw_target.lower())
            if canonical:
                instr.target_id = canonical
            else:
                resolution_errors.append(
                    f"Step {instr.step_index} references unknown asset/clip '{raw_target}'."
                )

    return resolved_plan, resolution_errors


def validate_plan_against_project(plan: EditingPlan, project: Any) -> ValidationResult:
    """Verify an AI-generated EditingPlan against actual project media assets and durations."""
    errors: list[str] = []
    warnings: list[str] = []

    known_asset_ids = {m.asset_id for m in project.media_references}
    known_paths = {m.file_path for m in project.media_references}
    total_video_dur = sum(
        (m.duration_seconds or 0.0) for m in project.media_references if m.media_type == "video"
    )

    if plan.intent.constraints.target_duration_seconds:
        req_dur = plan.intent.constraints.target_duration_seconds
        if total_video_dur > 0 and req_dur > total_video_dur:
            warnings.append(
                f"Requested duration ({req_dur:.1f}s) exceeds available raw video footage ({total_video_dur:.1f}s)."
            )

    tl_clip_ids = {c.id for t in project.get_active_timeline().tracks for c in t.clips}
    for instr in plan.instructions:
        if instr.operation in {"add_clip", "trim_clip", "split_clip"} and instr.target_id:
            if (
                instr.target_id not in known_asset_ids
                and instr.target_id not in known_paths
                and instr.target_id not in tl_clip_ids
            ):
                errors.append(
                    f"Step {instr.step_index} references unknown asset/clip '{instr.target_id}'."
                )
        if not instr.supported_in_current_phase or instr.operation == "unsupported_future_step":
            warnings.append(f"Step {instr.step_index} requires future capability: {instr.notes or instr.operation}")

    if plan.unsupported_requests:
        warnings.append(f"Unsupported requested features flagged: {plan.unsupported_requests}")

    return ValidationResult(valid=not errors, errors=errors, warnings=warnings)
