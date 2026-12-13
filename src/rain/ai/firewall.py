"""RAIN Firewall: Fail-closed centralized zero-cost & privacy enforcement for cloud AI."""

from __future__ import annotations

import time
from enum import Enum
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from rain.ai.providers.base import CostClassification
from rain.core.config import RainSettings

TRUSTED_CLOUD_HOSTS: dict[str, set[str]] = {
    "groq": {"api.groq.com"},
    "gemini": {"generativelanguage.googleapis.com"},
    "openrouter": {"openrouter.ai"},
}


class FirewallStatus(str, Enum):
    """Explicit fail-closed decision states from RAIN Firewall."""

    FREE_MODEL_VERIFIED = "FREE_MODEL_VERIFIED"
    FREE_TIER_UNVERIFIED = "FREE_TIER_UNVERIFIED"
    PAID_MODEL_BLOCKED = "PAID_MODEL_BLOCKED"
    UNKNOWN_PRICING_BLOCKED = "UNKNOWN_PRICING_BLOCKED"
    QUOTA_EXHAUSTED = "QUOTA_EXHAUSTED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    PRIVACY_RESTRICTION = "PRIVACY_RESTRICTION"
    BILLING_STATUS_UNVERIFIED = "BILLING_STATUS_UNVERIFIED"


class FirewallCheckRequest(BaseModel):
    """Inputs evaluated by RAIN Firewall before any cloud inference request."""

    provider_id: str
    model_id: str
    endpoint_url: str
    cost_classification: CostClassification
    pricing_known: bool = False
    input_price_per_token: float | None = None
    output_price_per_token: float | None = None
    account_eligible: bool = False
    free_tier_conditions: str = ""
    has_media_upload: bool = False
    has_tool_charges: bool = False
    quota_exhausted: bool = False
    provider_available: bool = True
    verified_at_epoch: float | None = None


class FirewallDecision(BaseModel):
    """Fail-closed authorization decision."""

    allowed: bool
    status: FirewallStatus
    reason: str
    checked_at_epoch: float = Field(default_factory=time.time)


class ZeroCostFirewall:
    """Centralized, fail-closed zero-cost & SSRF/privacy firewall."""

    def __init__(self, settings: RainSettings, *, verification_ttl_seconds: float = 300.0) -> None:
        self.settings = settings
        self.verification_ttl_seconds = verification_ttl_seconds
        self._cache: dict[tuple[str, str], FirewallDecision] = {}

    @staticmethod
    def validate_trusted_endpoint(provider_id: str, endpoint_url: str) -> tuple[bool, str]:
        parsed = urlparse(endpoint_url)
        if parsed.scheme.lower() != "https":
            return False, f"Endpoint '{endpoint_url}' must use HTTPS."
        allowed_hosts = TRUSTED_CLOUD_HOSTS.get(provider_id)
        if not allowed_hosts or (parsed.hostname or "").lower() not in allowed_hosts:
            return False, f"Untrusted endpoint host '{parsed.hostname}' for provider '{provider_id}'."
        return True, "Trusted HTTPS endpoint."

    def evaluate(self, req: FirewallCheckRequest, *, use_cache: bool = True) -> FirewallDecision:
        now = time.time()
        cache_key = (req.provider_id, req.model_id)

        # Always re-check dynamic runtime & privacy flags before cache hit
        if not self.settings.allow_cloud_inference:
            return FirewallDecision(
                allowed=False,
                status=FirewallStatus.PRIVACY_RESTRICTION,
                reason="Cloud inference is disabled (RAIN_ALLOW_CLOUD_INFERENCE=false).",
            )
        if req.has_media_upload and not self.settings.allow_external_media_upload:
            return FirewallDecision(
                allowed=False,
                status=FirewallStatus.PRIVACY_RESTRICTION,
                reason="External media upload is disabled (RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false).",
            )
        if not req.provider_available:
            return FirewallDecision(
                allowed=False,
                status=FirewallStatus.PROVIDER_UNAVAILABLE,
                reason=f"Provider '{req.provider_id}' is unavailable.",
            )
        if req.quota_exhausted:
            return FirewallDecision(
                allowed=False,
                status=FirewallStatus.QUOTA_EXHAUSTED,
                reason=f"Free quota exhausted for '{req.provider_id}/{req.model_id}'.",
            )

        ok_host, host_msg = self.validate_trusted_endpoint(req.provider_id, req.endpoint_url)
        if not ok_host:
            return FirewallDecision(
                allowed=False,
                status=FirewallStatus.PRIVACY_RESTRICTION,
                reason=host_msg,
            )

        if use_cache and cache_key in self._cache:
            cached = self._cache[cache_key]
            if (now - cached.checked_at_epoch) <= self.verification_ttl_seconds:
                return cached

        # Fail-closed pricing & eligibility checks
        if req.cost_classification == CostClassification.PAID or req.has_tool_charges:
            return FirewallDecision(
                allowed=False,
                status=FirewallStatus.PAID_MODEL_BLOCKED,
                reason=f"Model '{req.model_id}' is classified as paid or incurs tool charges.",
            )
        if not req.pricing_known or req.input_price_per_token is None or req.output_price_per_token is None:
            return FirewallDecision(
                allowed=False,
                status=FirewallStatus.UNKNOWN_PRICING_BLOCKED,
                reason=f"Missing pricing metadata for '{req.provider_id}/{req.model_id}'; never assume unknown is free.",
            )
        if req.input_price_per_token > 0.0 or req.output_price_per_token > 0.0:
            return FirewallDecision(
                allowed=False,
                status=FirewallStatus.PAID_MODEL_BLOCKED,
                reason=(
                    f"Non-zero pricing detected for '{req.model_id}' "
                    f"(in={req.input_price_per_token}, out={req.output_price_per_token})."
                ),
            )
        if req.cost_classification == CostClassification.UNVERIFIED_CLOUD:
            return FirewallDecision(
                allowed=False,
                status=FirewallStatus.BILLING_STATUS_UNVERIFIED,
                reason=f"Billing/free-tier status unverified for '{req.provider_id}/{req.model_id}'.",
            )
        if not req.account_eligible:
            return FirewallDecision(
                allowed=False,
                status=FirewallStatus.FREE_TIER_UNVERIFIED,
                reason=f"Account-level free-tier eligibility not verified for '{req.provider_id}'.",
            )
        if req.verified_at_epoch is not None and (now - req.verified_at_epoch) > self.verification_ttl_seconds:
            return FirewallDecision(
                allowed=False,
                status=FirewallStatus.FREE_TIER_UNVERIFIED,
                reason="Stale pricing verification expired; refresh model pricing first.",
            )

        decision = FirewallDecision(
            allowed=True,
            status=FirewallStatus.FREE_MODEL_VERIFIED,
            reason=f"Verified zero-cost free-tier model '{req.provider_id}/{req.model_id}'.",
            checked_at_epoch=now,
        )
        self._cache[cache_key] = decision
        return decision

    def invalidate_cache(self) -> None:
        self._cache.clear()
