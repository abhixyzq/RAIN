"""Bounded Self-Correction Loop & AI Metadata Creative Review (Zero-Cost Enforced)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from rain.ai.gateway import RainCloudGateway
from rain.ai.providers.base import ChatMessage, InferenceRequest
from rain.core.config import RainSettings
from rain.media.ffmpeg import FfmpegRunner
from rain.orchestration.adaptive_budget import compute_adaptive_token_budget, extract_and_validate_json
from rain.quality.inspector import RainInspector
from rain.quality.regression_guard import check_quality_regression
from rain.quality.repair_planner import build_repair_plan, execute_repair_plan
from rain.quality.schemas import (
    FinalQualityReport,
    QualityInspectionRequest,
    QualityInspectionResult,
    RefinementIteration,
    RepairOperation,
    RepairRecommendation,
)
from rain.timeline.models import Project


class AiReviewOutput(BaseModel):
    """Structured AI review output from metadata inspection (never claims multimodal frame viewing)."""

    creative_summary: str
    suggested_action: Literal[
        "none",
        "normalize_audio_loudness",
        "attenuate_audio_gain",
        "clamp_text_to_safe_area",
        "fix_export_resolution",
    ] = "none"
    rationale: str = ""
    parameters: dict[str, object] = Field(default_factory=dict)


def run_ai_metadata_review(
    inspection: QualityInspectionResult,
    *,
    gateway: RainCloudGateway,
    candidates: list[tuple[str, str]],
) -> tuple[AiReviewOutput | None, dict[str, object]]:
    """Run authorized free cloud text inference on inspection metadata (never uploads media)."""
    budget = compute_adaptive_token_budget(schema_complexity="small", is_reasoning_model=True)
    summary_payload = {
        "scorecard": inspection.scorecard.model_dump(),
        "defects": [d.model_dump() for d in inspection.defects],
        "requirements": [r.model_dump() for r in inspection.requirements],
    }
    req = InferenceRequest(
        model_id=candidates[0][1],
        provider_id=candidates[0][0],
        messages=[
            ChatMessage(
                role="system",
                content=(
                    "You are RAIN Quality Reviewer. You are inspecting structured metadata ONLY (not raw video frames). "
                    "Return ONLY JSON with keys: creative_summary (str), suggested_action "
                    "('none'|'normalize_audio_loudness'|'attenuate_audio_gain'|'clamp_text_to_safe_area'|'fix_export_resolution'), "
                    "rationale (str), parameters (dict)."
                ),
            ),
            ChatMessage(role="user", content=json.dumps(summary_payload)),
        ],
        temperature=0.2,
        max_tokens=budget["max_tokens"],
    )
    res = gateway.execute_with_failover(candidates, req, project_id=inspection.project_id, use_cache=False)
    parsed = extract_and_validate_json(res.response.content, AiReviewOutput)
    return parsed, {
        "provider_id": res.response.provider_id,
        "model_id": res.response.model_id,
        "prompt_tokens": res.response.usage.prompt_tokens or 0,
        "completion_tokens": res.response.usage.completion_tokens or 0,
        "cost_usd": 0.0,
    }


def run_bounded_refinement(
    project: Project,
    insp_request: QualityInspectionRequest,
    output_dir: Path,
    *,
    max_iterations: int = 2,
    ai_recommendations: list[RepairRecommendation] | None = None,
    runner: FfmpegRunner | None = None,
) -> FinalQualityReport:
    """Inspect -> Plan Repair -> Checkpoint -> Execute -> Re-inspect -> Regression Guard."""
    r = runner or FfmpegRunner()
    inspector = RainInspector(runner=r)
    initial = inspector.inspect_output(insp_request)
    current_insp = initial
    current_project = project.model_copy(deep=True)
    iterations: list[RefinementIteration] = []

    if initial.passed_mandatory_gates and not initial.defects:
        return FinalQualityReport(
            project_id=project.id,
            initial_inspection=initial,
            final_inspection=initial,
            iterations=[],
            multimodal_review_status="BLOCKED",
            verified=True,
        )

    for it in range(1, max_iterations + 1):
        checkpoint_proj = current_project.model_copy(deep=True)
        plan = build_repair_plan(current_insp, ai_recommendations=ai_recommendations if it == 1 else None)
        if not plan.recommendations:
            iterations.append(
                RefinementIteration(
                    iteration=it,
                    before_score=current_insp.scorecard.overall_score,
                    defects_before=len(current_insp.defects),
                    accepted=False,
                    stop_reason="No repairable defects remaining.",
                )
            )
            break

        rep_out = output_dir / f"repaired_iter_{it}.mp4"
        rep_res = execute_repair_plan(current_project, plan, rep_out, runner=r)
        if not rep_res.repaired_output_path:
            break

        next_req = insp_request.model_copy(update={"output_path": rep_res.repaired_output_path})
        after_insp = inspector.inspect_output(next_req)
        reg = check_quality_regression(current_insp, after_insp)

        if reg.regressed:
            current_project = checkpoint_proj  # Rollback
            iterations.append(
                RefinementIteration(
                    iteration=it,
                    before_score=current_insp.scorecard.overall_score,
                    after_score=after_insp.scorecard.overall_score,
                    defects_before=len(current_insp.defects),
                    defects_after=len(after_insp.defects),
                    accepted=False,
                    stop_reason=f"Regression rejected & rolled back: {'; '.join(reg.reasons)}",
                )
            )
            break

        current_insp = after_insp
        iterations.append(
            RefinementIteration(
                iteration=it,
                before_score=initial.scorecard.overall_score if it == 1 else iterations[-1].after_score or 0.0,
                after_score=after_insp.scorecard.overall_score,
                defects_before=len(initial.defects) if it == 1 else iterations[-1].defects_after or 0,
                defects_after=len(after_insp.defects),
                accepted=True,
                stop_reason="Passed mandatory gates." if after_insp.passed_mandatory_gates and not after_insp.defects else "Improved.",
            )
        )
        if after_insp.passed_mandatory_gates and not after_insp.defects:
            break

    return FinalQualityReport(
        project_id=project.id,
        initial_inspection=initial,
        final_inspection=current_insp,
        iterations=iterations,
        multimodal_review_status="BLOCKED",
        verified=current_insp.passed_mandatory_gates,
    )
