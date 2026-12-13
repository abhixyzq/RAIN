"""Generative Zero-Cost Firewall & Capability-Based Generation Router."""

from __future__ import annotations

from rain.generate.provider_registry import GenerationProviderRegistry
from rain.generate.schemas import GenerationCostReport, GenerationProvider, GenerationRequest


class GenerationFirewall:
    """Enforces zero-cost, privacy, and resource bounds before any generation executes."""

    def __init__(self, registry: GenerationProviderRegistry | None = None) -> None:
        self.registry = registry or GenerationProviderRegistry()

    def authorize(self, request: GenerationRequest) -> tuple[GenerationProvider | None, GenerationCostReport]:
        if request.constraints.allow_paid:
            return None, GenerationCostReport(
                cost_usd=0.0,
                classification="PAID_MODEL_BLOCKED",
                allowed=False,
                reason="Paid generation is permanently prohibited by RAIN runtime policy.",
            )

        candidates = [
            p
            for p in self.registry.list_providers()
            if (request.provider_id is None or p.provider_id == request.provider_id)
            and any(c.modality == request.modality for c in p.capabilities)
        ]
        if not candidates:
            return None, GenerationCostReport(
                cost_usd=0.0,
                classification="UNKNOWN_PRICING_BLOCKED",
                allowed=False,
                reason=f"No registered provider supports modality '{request.modality}'.",
            )

        for prov in candidates:
            if prov.status != "VERIFIED":
                continue
            if prov.requires_external_upload and request.references and not request.constraints.allow_external_media_upload:
                continue
            cls_tag = "ZERO_LOCAL" if prov.category in {"procedural", "classical_dsp", "local_neural"} else "FREE_TIER_VERIFIED"
            return prov, GenerationCostReport(
                cost_usd=0.0,
                classification=cls_tag,
                allowed=True,
                reason=f"Authorized verified zero-cost provider '{prov.provider_id}'.",
            )

        first = candidates[0]
        return None, GenerationCostReport(
            cost_usd=0.0,
            classification="UNKNOWN_PRICING_BLOCKED" if first.category == "cloud_neural" else "ZERO_LOCAL",
            allowed=False,
            reason=f"Provider '{first.provider_id}' is {first.status}: {first.status_reason}",
        )
