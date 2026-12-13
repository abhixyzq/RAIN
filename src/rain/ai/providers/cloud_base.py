"""Shared cloud provider types, rate-limit header parsing, and async/sync base adapter."""

from __future__ import annotations

import time
from typing import Any

from pydantic import BaseModel, Field

from rain.ai.firewall import FirewallCheckRequest, FirewallDecision, ZeroCostFirewall
from rain.ai.providers.base import CostClassification, InferenceProvider, InferenceRequest, InferenceResponse


class RateLimitSnapshot(BaseModel):
    """Parsed rate-limit headers from a cloud provider response."""

    remaining_requests: int | None = None
    remaining_tokens: int | None = None
    limit_requests: int | None = None
    limit_tokens: int | None = None
    reset_requests_seconds: float | None = None
    retry_after_seconds: float | None = None
    captured_at_epoch: float = Field(default_factory=time.time)


class DiscoveredCloudModel(BaseModel):
    """Normalized cloud model metadata from dynamic provider discovery."""

    provider_id: str
    model_id: str
    display_name: str
    family: str = "unknown"
    context_length: int = 8192
    modalities: list[str] = Field(default_factory=lambda: ["text"])
    supports_structured_output: bool = False
    supports_tool_calling: bool = False
    supports_reasoning: bool = False
    pricing_known: bool = False
    input_price_per_token: float | None = None
    output_price_per_token: float | None = None
    cost_classification: CostClassification = CostClassification.UNVERIFIED_CLOUD
    account_eligible: bool = False
    free_tier_conditions: str = ""
    raw_actual_model: str | None = None
    verified_at_epoch: float = Field(default_factory=time.time)


class ProviderApiError(RuntimeError):
    """Structured cloud provider error with HTTP status and rate-limit metadata."""

    def __init__(
        self,
        provider_id: str,
        message: str,
        *,
        status_code: int | None = None,
        is_rate_limit: bool = False,
        is_auth_error: bool = False,
        rate_limit: RateLimitSnapshot | None = None,
    ) -> None:
        self.provider_id = provider_id
        self.status_code = status_code
        self.is_rate_limit = is_rate_limit
        self.is_auth_error = is_auth_error
        self.rate_limit = rate_limit
        super().__init__(f"[{provider_id}] {message}")


def parse_rate_limit_headers(headers: Any) -> RateLimitSnapshot:
    """Extract standard x-ratelimit-* and retry-after headers safely."""

    def _int(name: str) -> int | None:
        val = headers.get(name)
        if val is not None and str(val).strip().isdigit():
            return int(str(val).strip())
        return None

    def _float(name: str) -> float | None:
        val = headers.get(name)
        if val is None:
            return None
        s = str(val).strip().rstrip("s")
        try:
            return float(s)
        except ValueError:
            return None

    return RateLimitSnapshot(
        remaining_requests=_int("x-ratelimit-remaining-requests"),
        remaining_tokens=_int("x-ratelimit-remaining-tokens"),
        limit_requests=_int("x-ratelimit-limit-requests"),
        limit_tokens=_int("x-ratelimit-limit-tokens"),
        reset_requests_seconds=_float("x-ratelimit-reset-requests"),
        retry_after_seconds=_float("retry-after"),
    )


class BaseCloudProvider(InferenceProvider):
    """Base class for cloud inference adapters gated by ZeroCostFirewall."""

    def __init__(
        self,
        *,
        api_key: str,
        firewall: ZeroCostFirewall,
        endpoint_url: str,
    ) -> None:
        self._api_key = api_key.strip()
        self.firewall = firewall
        self.endpoint_url = endpoint_url.rstrip("/")
        self.last_rate_limit: RateLimitSnapshot | None = None
        self._discovered_cache: dict[str, DiscoveredCloudModel] = {}

    @property
    def has_api_key(self) -> bool:
        return bool(self._api_key)

    def discover_models(self, *, refresh: bool = False) -> list[DiscoveredCloudModel]:
        """Discover models dynamically from provider API."""
        raise NotImplementedError

    def check_firewall(self, model_meta: DiscoveredCloudModel, *, has_media_upload: bool = False) -> FirewallDecision:
        """Enforce RAIN Firewall before any live inference call."""
        return self.firewall.evaluate(
            FirewallCheckRequest(
                provider_id=self.provider_id,
                model_id=model_meta.model_id,
                endpoint_url=self.endpoint_url,
                cost_classification=model_meta.cost_classification,
                pricing_known=model_meta.pricing_known,
                input_price_per_token=model_meta.input_price_per_token,
                output_price_per_token=model_meta.output_price_per_token,
                account_eligible=model_meta.account_eligible,
                free_tier_conditions=model_meta.free_tier_conditions,
                has_media_upload=has_media_upload,
                provider_available=self.has_api_key,
                verified_at_epoch=model_meta.verified_at_epoch,
            )
        )

    async def agenerate(self, request: InferenceRequest) -> InferenceResponse:
        """Async inference method."""
        raise NotImplementedError
