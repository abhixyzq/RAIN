"""Optional free-tier cloud inference provider interface (disabled by default)."""

from __future__ import annotations

import threading
import time
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from rain.ai.providers.base import (
    CostClassification,
    InferenceProvider,
    InferenceRequest,
    InferenceResponse,
    ProviderCapabilities,
    ProviderHealth,
    UsageMetrics,
)


class FreeCloudConfig(BaseModel):
    """Configuration for an optional user-configured OpenAI-compatible free endpoint."""

    provider_id: str = "free_cloud"
    enabled: bool = False
    endpoint_url: str = ""
    api_key_env_var: str = ""
    billing_verified_free: bool = False
    free_tier_conditions: str = "Unverified — disabled by default."
    max_requests_per_minute: int = Field(default=10, ge=1, le=120)
    allow_raw_media_upload: bool = False  # Always False by default


class OptionalFreeCloudProvider(InferenceProvider):
    """Strict policy-gated optional free cloud provider."""

    def __init__(self, config: FreeCloudConfig | None = None) -> None:
        self.config = config or FreeCloudConfig()
        self._request_timestamps: list[float] = []

    @property
    def provider_id(self) -> str:
        return self.config.provider_id

    def capabilities(self) -> ProviderCapabilities:
        cost = (
            CostClassification.FREE_TIER_VERIFIED
            if self.config.billing_verified_free
            else CostClassification.UNVERIFIED_CLOUD
        )
        return ProviderCapabilities(
            text_generation=True,
            structured_generation=True,
            chat_completion=True,
            streaming=False,
            embeddings=False,
            image_understanding=False,
            video_understanding=False,
            tool_calling=False,
            is_local=False,
            cost_classification=cost,
        )

    def health_check(self) -> ProviderHealth:
        if not self.config.enabled:
            return ProviderHealth(
                provider_id=self.provider_id,
                available=False,
                endpoint=self.config.endpoint_url or None,
                error="Disabled by default (local-first policy).",
            )
        if not self.config.billing_verified_free:
            return ProviderHealth(
                provider_id=self.provider_id,
                available=False,
                endpoint=self.config.endpoint_url or None,
                error="Billing status unverified; disabled under zero-mandatory-cost policy.",
            )
        if not self.config.endpoint_url:
            return ProviderHealth(
                provider_id=self.provider_id,
                available=False,
                error="No endpoint URL configured.",
            )
        return ProviderHealth(
            provider_id=self.provider_id,
            available=True,
            endpoint=self.config.endpoint_url,
        )

    def _enforce_rate_limit(self) -> None:
        now = time.monotonic()
        self._request_timestamps = [t for t in self._request_timestamps if now - t < 60.0]
        if len(self._request_timestamps) >= self.config.max_requests_per_minute:
            raise RuntimeError(
                f"Rate limit reached ({self.config.max_requests_per_minute} req/min) for '{self.provider_id}'."
            )
        self._request_timestamps.append(now)

    def generate(
        self,
        request: InferenceRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> InferenceResponse:
        if not self.config.enabled:
            raise PermissionError(f"Cloud provider '{self.provider_id}' is disabled.")
        if not self.config.billing_verified_free:
            raise PermissionError(
                f"Cloud provider '{self.provider_id}' has unverified billing status and is blocked."
            )
        self._enforce_rate_limit()

        import os

        api_key = os.environ.get(self.config.api_key_env_var, "") if self.config.api_key_env_var else ""
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        if not messages and request.prompt:
            messages = [{"role": "user", "content": request.prompt}]

        start = time.monotonic()
        with httpx.Client(timeout=request.timeout_seconds) as client:
            resp = client.post(
                f"{self.config.endpoint_url.rstrip('/')}/chat/completions",
                headers=headers,
                json={
                    "model": request.model_id,
                    "messages": messages,
                    "temperature": request.temperature,
                    "max_tokens": request.max_tokens,
                },
            )
            if resp.status_code == 429:
                raise RuntimeError("Free cloud provider quota/rate limit exceeded (HTTP 429).")
            resp.raise_for_status()
            data = resp.json()

        content = str(data["choices"][0]["message"]["content"])
        usage_raw = data.get("usage") or {}
        return InferenceResponse(
            model_id=request.model_id,
            provider_id=self.provider_id,
            content=content,
            usage=UsageMetrics(
                prompt_tokens=usage_raw.get("prompt_tokens"),
                completion_tokens=usage_raw.get("completion_tokens"),
                total_tokens=usage_raw.get("total_tokens"),
                latency_ms=round((time.monotonic() - start) * 1000.0, 2),
            ),
            cost_classification=CostClassification.FREE_TIER_VERIFIED,
        )
