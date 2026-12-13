"""RAIN Creative Critic: layered deterministic, heuristic, and optional AI review."""

from __future__ import annotations

from rain.ai.gateway import RainCloudGateway
from rain.ai.providers.base import ChatMessage, InferenceRequest
from rain.ai.structured import EditingPlan, ValidationResult, extract_json_object, validate_plan_against_project
from rain.director.pacing_continuity import evaluate_continuity
from rain.director.plan_compiler import evaluate_plan_capabilities
from rain.director.schemas import CreativeBrief, CriticAssessment, Storyboard
from rain.timeline.models import Project
from rain.vision.footage_index import FootageKnowledgeIndex


def assess_creative_plan(
    *,
    brief: CreativeBrief,
    storyboard: Storyboard,
    editing_plan: EditingPlan,
    project: Project,
    index: FootageKnowledgeIndex,
    gateway: RainCloudGateway | None = None,
    reviewer_candidates: list[tuple[str, str]] | None = None,
) -> CriticAssessment:
    """Perform layered review; AI reviewer can never override deterministic validation failures."""
    det_val = validate_plan_against_project(editing_plan, project)
    cap_plan = evaluate_plan_capabilities(editing_plan, project)
    cont_rep = evaluate_continuity(storyboard, project, index)

    blockers: list[str] = list(det_val.errors)
    if cap_plan.missing_assets:
        blockers.append(f"Missing assets: {cap_plan.missing_assets}")

    req_notes: list[str] = []
    if brief.target_duration_seconds:
        diff = abs(storyboard.total_duration_seconds - brief.target_duration_seconds)
        req_notes.append(
            f"Target duration {brief.target_duration_seconds}s vs planned {storyboard.total_duration_seconds}s (diff={diff:.2f}s)."
        )
    if cap_plan.pending_advanced_operations:
        req_notes.append(
            f"{len(cap_plan.pending_advanced_operations)} requested operation(s) are unsupported in Phase 05 and disclosed."
        )

    heuristic_notes = [i.description for i in cont_rep.issues] or ["No major continuity warnings detected."]
    unverified_notes: list[str] = []
    if storyboard.semantic_disclosure:
        unverified_notes.append(storyboard.semantic_disclosure)

    ai_notes: list[str] = []
    ai_approved = True
    if gateway and reviewer_candidates and not blockers:
        req = InferenceRequest(
            model_id=reviewer_candidates[0][1],
            messages=[
                ChatMessage(
                    role="user",
                    content=(
                        f"Review this storyboard ({len(storyboard.scenes)} scenes, {storyboard.total_duration_seconds}s) "
                        f"against objective: '{brief.primary_objective}'. Return ONLY JSON: "
                        '{"approved": true, "notes": ["..."]}'
                    ),
                )
            ],
            json_schema={"type": "object"},
            temperature=0.1,
            max_tokens=300,
        )
        try:
            gw_res = gateway.execute_with_failover(reviewer_candidates, req, project_id=project.id, use_cache=True)
            data = extract_json_object(gw_res.response.content)
            ai_approved = bool(data.get("approved", True))
            ai_notes = [str(n) for n in (data.get("notes") or [])]
        except Exception as exc:
            ai_notes = [f"AI review skipped: {exc}"]

    # Deterministic failures always block approval regardless of AI reviewer
    final_approved = (len(blockers) == 0) and det_val.valid and ai_approved

    return CriticAssessment(
        deterministic_validation=det_val,
        requirement_satisfaction_notes=req_notes,
        heuristic_continuity_notes=heuristic_notes,
        ai_creative_notes=ai_notes,
        unverified_visual_notes=unverified_notes,
        approved=final_approved,
        blocker_reasons=blockers,
    )
