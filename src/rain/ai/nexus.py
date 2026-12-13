"""RAIN Nexus: Bounded multi-model collaboration and Phase 04 multimodal request preparation."""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, Field

from rain.ai.cortex import ContextSegment, RainCortex
from rain.ai.gateway import RainCloudGateway
from rain.ai.providers.base import ChatMessage, InferenceRequest
from rain.ai.structured import (
    EditingPlan,
    ValidationResult,
    extract_json_object,
    resolve_plan_asset_references,
    validate_plan_against_project,
)
from rain.core.config import RainSettings
from rain.timeline.models import Project


class MultimodalPrepRequest(BaseModel):
    """Privacy-aware Phase 04 multimodal pipeline interface (uploads disabled in Phase 03.2)."""

    project_id: str
    sampled_frame_paths: list[str] = Field(default_factory=list)
    contact_sheet_paths: list[str] = Field(default_factory=list)
    transcript_text: str = ""
    scene_metadata: list[dict[str, Any]] = Field(default_factory=list)
    user_upload_consent: bool = False

    def assert_upload_authorized(self, settings: RainSettings) -> None:
        if (self.sampled_frame_paths or self.contact_sheet_paths) and (
            not settings.allow_external_media_upload or not self.user_upload_consent
        ):
            raise PermissionError(
                "External media upload is disabled (requires RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=true and user_upload_consent=True)."
            )


class NexusReviewResult(BaseModel):
    """Cross-model review verdict."""

    reviewer_provider: str
    reviewer_model: str
    approved: bool
    feedback: str
    warnings: list[str] = Field(default_factory=list)


class NexusCollaborationResult(BaseModel):
    """Complete bounded multi-model planning + review + validation result."""

    planner_provider: str
    planner_model: str
    plan: EditingPlan
    deterministic_validation: ValidationResult
    review: NexusReviewResult | None = None
    calls_used: int
    total_tokens_used: int


class NexusOrchestrator:
    """Coordinates bounded multi-model planning, cross-model review, and deterministic validation."""

    def __init__(self, gateway: RainCloudGateway, cortex: RainCortex | None = None) -> None:
        self.gateway = gateway
        self.cortex = cortex or RainCortex()

    def plan_and_review(
        self,
        *,
        user_prompt: str,
        project: Project,
        planner_candidates: list[tuple[str, str]],
        reviewer_candidates: list[tuple[str, str]] | None = None,
        max_calls: int = 3,
    ) -> NexusCollaborationResult:
        project_summary = self.cortex.summarize_project(project)
        segments = [
            ContextSegment(name="Creative Request", priority=100, content=user_prompt, is_protected=True),
            ContextSegment(
                name="Zero-Cost & Honesty Policy",
                priority=95,
                content=(
                    "Use ONLY existing project media references. Never invent nonexistent footage. "
                    "List any unsupported future features (e.g. Hindi TTS narration, kinetic typography, "
                    "complex transitions) in unsupported_requests."
                ),
                is_protected=True,
            ),
            ContextSegment(name="Approved Project Summary", priority=85, content=project_summary),
        ]
        ctx = self.cortex.assemble(
            (
                "You are RAIN Master Director. Return ONLY a valid JSON object matching this exact schema:\n"
                f"{json.dumps(EditingPlan.model_json_schema())}"
            ),
            segments,
            token_budget=6000,
        )

        calls = 0
        tokens = 0
        messages = [ChatMessage(role="user", content=ctx.user_context)]
        plan: EditingPlan | None = None
        gw_plan = None
        last_err = ""

        for attempt in range(2):
            plan_req = InferenceRequest(
                model_id=planner_candidates[0][1],
                system_instruction=ctx.system_prompt,
                messages=messages,
                json_schema=EditingPlan.model_json_schema(),
                temperature=0.2,
                max_tokens=2000,
            )
            gw_plan = self.gateway.execute_with_failover(
                planner_candidates,
                plan_req,
                project_id=project.id,
                use_cache=False,
            )
            calls += 1
            tokens += gw_plan.response.usage.total_tokens or 0
            try:
                data = extract_json_object(gw_plan.response.content)
                candidate_plan = EditingPlan.model_validate(data)
                resolved_plan, res_errs = resolve_plan_asset_references(candidate_plan, project)
                det_val = validate_plan_against_project(resolved_plan, project)
                if res_errs:
                    det_val.valid = False
                    det_val.errors = list(dict.fromkeys([*res_errs, *det_val.errors]))
                plan = resolved_plan
                if det_val.valid:
                    break
                if attempt == 0 and calls < max_calls:
                    messages.append(ChatMessage(role="assistant", content=gw_plan.response.content))
                    messages.append(
                        ChatMessage(
                            role="user",
                            content=(
                                f"Asset/plan validation failed: {det_val.errors}. "
                                "Fix target_id to use exact aliases (A1, A2, ...) or asset_id from Approved Project Summary."
                            ),
                        )
                    )
            except Exception as exc:
                last_err = str(exc)
                if attempt == 0 and calls < max_calls:
                    messages.append(ChatMessage(role="assistant", content=gw_plan.response.content))
                    messages.append(
                        ChatMessage(
                            role="user",
                            content=f"Schema validation failed: {last_err}. Fix the JSON and return ONLY valid EditingPlan JSON.",
                        )
                    )
                else:
                    raise

        assert plan is not None and gw_plan is not None
        # det_val already computed on final resolved plan

        review_res: NexusReviewResult | None = None
        if reviewer_candidates and calls < max_calls:
            rev_prompt = (
                f"Review this EditingPlan JSON against the user request and project constraints.\n"
                f"User Request: {user_prompt}\n"
                f"Deterministic Validation: valid={det_val.valid}, warnings={det_val.warnings}\n"
                f"Plan JSON:\n{plan.model_dump_json(indent=2)}\n\n"
                "Return ONLY JSON: {\"approved\": true/false, \"feedback\": \"short review\", \"warnings\": [\"...\"]}."
            )
            rev_req = InferenceRequest(
                model_id=reviewer_candidates[0][1],
                messages=[ChatMessage(role="user", content=rev_prompt)],
                json_schema={"type": "object", "properties": {"approved": {"type": "boolean"}, "feedback": {"type": "string"}}},
                temperature=0.1,
                max_tokens=400,
            )
            try:
                gw_rev = self.gateway.execute_with_failover(
                    reviewer_candidates,
                    rev_req,
                    project_id=project.id,
                    use_cache=False,
                )
                calls += 1
                tokens += gw_rev.response.usage.total_tokens or 0
                rev_data = extract_json_object(gw_rev.response.content)
                review_res = NexusReviewResult(
                    reviewer_provider=gw_rev.response.provider_id,
                    reviewer_model=gw_rev.response.model_id,
                    approved=bool(rev_data.get("approved", True)),
                    feedback=str(rev_data.get("feedback") or "Reviewed."),
                    warnings=[str(w) for w in (rev_data.get("warnings") or [])],
                )
            except Exception as exc:
                review_res = NexusReviewResult(
                    reviewer_provider="none",
                    reviewer_model="none",
                    approved=det_val.valid,
                    feedback=f"Cross-model review skipped/failed: {exc}",
                )

        return NexusCollaborationResult(
            planner_provider=gw_plan.response.provider_id,
            planner_model=gw_plan.response.model_id,
            plan=plan,
            deterministic_validation=det_val,
            review=review_res,
            calls_used=calls,
            total_tokens_used=tokens,
        )
