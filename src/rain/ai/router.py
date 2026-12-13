"""Capability-based, resource-aware, zero-cost-enforced Model Router."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from rain.ai.model_hub import ModelRecord
from rain.ai.providers.base import CostClassification, ProviderRegistry
from rain.ai.resource_manager import AIResourceManager, ResourceBudget


class RoutingPolicy(str, Enum):
    """Model selection policies (all obey zero mandatory cost)."""

    LOCAL_ONLY = "local_only"
    FREE_ONLY = "free_only"
    PRIVACY_FIRST = "privacy_first"
    QUALITY_FIRST = "quality_first"
    RESOURCE_AWARE = "resource_aware"


class RoutingCategory(str, Enum):
    """Dynamic Phase 03.2 task routing categories."""

    FAST_RESPONSE = "FAST_RESPONSE"
    ADVANCED_REASONING = "ADVANCED_REASONING"
    CREATIVE_DIRECTION = "CREATIVE_DIRECTION"
    SCRIPT_WRITING = "SCRIPT_WRITING"
    TIMELINE_PLANNING = "TIMELINE_PLANNING"
    STRUCTURED_GENERATION = "STRUCTURED_GENERATION"
    VISUAL_ANALYSIS = "VISUAL_ANALYSIS"
    AUDIO_ANALYSIS = "AUDIO_ANALYSIS"
    QUALITY_INSPECTION = "QUALITY_INSPECTION"
    ERROR_CORRECTION = "ERROR_CORRECTION"


class RoutingTask(BaseModel):
    """Task requirements used by the router to select a compatible model."""

    task_type: str = "creative_planning"
    category: RoutingCategory = RoutingCategory.CREATIVE_DIRECTION
    requires_structured_output: bool = True
    requires_tool_calling: bool = False
    requires_vision: bool = False
    required_languages: list[str] = Field(default_factory=lambda: ["en"])
    min_context_length: int = 4096
    privacy_sensitive: bool = False
    allow_cloud: bool = True


class RejectedCandidate(BaseModel):
    """Records why a candidate model was rejected during routing."""

    model_id: str
    reasons: list[str]


class RoutingDecision(BaseModel):
    """Explainable routing outcome with fallback chain or explicit blocker."""

    policy: RoutingPolicy
    selected_model_id: str | None = None
    selected_provider_id: str | None = None
    selection_reasons: list[str] = Field(default_factory=list)
    fallback_model_ids: list[str] = Field(default_factory=list)
    rejected_candidates: list[RejectedCandidate] = Field(default_factory=list)
    blocked: bool = False
    blocker_reason: str = ""
    resource_budget: ResourceBudget


class ModelRouter:
    """Selects optimal free, hardware-compatible models and records all decisions."""

    def __init__(
        self,
        resource_manager: AIResourceManager | None = None,
        provider_registry: ProviderRegistry | None = None,
    ) -> None:
        self.resource_manager = resource_manager or AIResourceManager()
        self.provider_registry = provider_registry

    def route(
        self,
        task: RoutingTask,
        candidates: list[ModelRecord],
        *,
        policy: RoutingPolicy = RoutingPolicy.RESOURCE_AWARE,
        budget: ResourceBudget | None = None,
    ) -> RoutingDecision:
        active_budget = budget or self.resource_manager.measure_budget()
        eligible: list[tuple[float, ModelRecord, list[str]]] = []
        rejected: list[RejectedCandidate] = []

        for model in candidates:
            reasons_rej: list[str] = []

            if model.installation_status not in {"installed", "cloud_remote"}:
                reasons_rej.append(f"Not installed (status={model.installation_status}).")
            if model.availability_status != "available":
                reasons_rej.append(f"Model unavailable (status={model.availability_status}).")

            # Provider cost & privacy checks
            is_local_provider = model.provider in {"ollama", "local_file", "llama_cpp", "openvino"}
            if not is_local_provider:
                if not task.allow_cloud:
                    reasons_rej.append("Cloud models disabled for this task.")
                if not model.account_eligible or model.cost_classification != CostClassification.FREE_TIER_VERIFIED.value:
                    reasons_rej.append(
                        f"Cloud model not verified free-tier eligible (cost={model.cost_classification}, eligible={model.account_eligible})."
                    )

            if policy in {RoutingPolicy.LOCAL_ONLY, RoutingPolicy.PRIVACY_FIRST} and not is_local_provider:
                reasons_rej.append(f"Remote provider '{model.provider}' disallowed by {policy.value}.")
            if task.privacy_sensitive and not is_local_provider:
                reasons_rej.append("Task is privacy_sensitive; external providers blocked.")

            if self.provider_registry is not None:
                try:
                    prov = self.provider_registry.get(model.provider)
                    caps = prov.capabilities()
                    if caps.cost_classification in {CostClassification.PAID, CostClassification.UNVERIFIED_CLOUD}:
                        reasons_rej.append(f"Cost classification '{caps.cost_classification.value}' blocked.")
                except KeyError:
                    pass

            if task.requires_structured_output and not model.supports_structured_output:
                reasons_rej.append("Does not support reliable structured JSON output.")
            if task.requires_tool_calling and not model.supports_tool_calling:
                reasons_rej.append("Does not support tool calling.")
            if task.requires_vision and not model.supports_vision:
                reasons_rej.append("Does not support vision input.")
            if model.context_length < task.min_context_length:
                reasons_rej.append(
                    f"Context length {model.context_length} < required {task.min_context_length}."
                )

            missing_langs = [lang for lang in task.required_languages if lang not in model.languages]
            if missing_langs:
                reasons_rej.append(f"Missing required language support: {missing_langs}.")

            if is_local_provider:
                fits, ram_msg = self.resource_manager.can_fit_model(model.estimated_ram_gb, active_budget)
                if not fits:
                    reasons_rej.append(ram_msg)
            else:
                ram_msg = "Remote cloud execution (0 GB local model RAM)."

            if reasons_rej:
                rejected.append(RejectedCandidate(model_id=model.model_id, reasons=reasons_rej))
                continue

            # Score eligible models dynamically by category, benchmarks, and latency
            score = 100.0
            reasons_ok: list[str] = [ram_msg]
            if is_local_provider:
                score += 20.0
                reasons_ok.append("Local zero-cost execution.")
            else:
                score += 10.0
                reasons_ok.append(f"Verified zero-cost cloud ({model.provider}).")
            if model.verification_status == "verified":
                score += 15.0
                reasons_ok.append("Verified eligibility/integrity.")
            if task.category in {
                RoutingCategory.ADVANCED_REASONING,
                RoutingCategory.CREATIVE_DIRECTION,
                RoutingCategory.QUALITY_INSPECTION,
            } and model.supports_reasoning:
                score += 15.0
                reasons_ok.append("Supports reasoning for complex task.")
            if task.category == RoutingCategory.FAST_RESPONSE and model.provider == "groq":
                score += 15.0
                reasons_ok.append("High-speed LPU inference suited for FAST_RESPONSE.")
            if model.benchmark_history:
                score += 10.0
                reasons_ok.append("Has recorded benchmark history.")

            eligible.append((score, model, reasons_ok))

        if not eligible:
            return RoutingDecision(
                policy=policy,
                rejected_candidates=rejected,
                blocked=True,
                blocker_reason=(
                    "No installed, free, hardware-compatible model satisfied all task & memory requirements."
                ),
                resource_budget=active_budget,
            )

        eligible.sort(key=lambda item: item[0], reverse=True)
        _, best, best_reasons = eligible[0]
        fallbacks = [m.model_id for _, m, _ in eligible[1:]]

        return RoutingDecision(
            policy=policy,
            selected_model_id=best.model_id,
            selected_provider_id=best.provider,
            selection_reasons=best_reasons,
            fallback_model_ids=fallbacks,
            rejected_candidates=rejected,
            blocked=False,
            resource_budget=active_budget,
        )
