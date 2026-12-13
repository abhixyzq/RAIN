"""RAIN Gateway: Unified cloud inference gateway with automatic free-provider failover."""

from __future__ import annotations

import threading
import time
from typing import Literal

from pydantic import BaseModel, Field

from rain.ai.cache import InferenceCache, compute_request_fingerprint
from rain.ai.cost_tracker import CostUsageTracker, UsageRecord
from rain.ai.firewall import ZeroCostFirewall
from rain.ai.providers.base import InferenceProvider, InferenceRequest, InferenceResponse
from rain.ai.providers.cloud_base import BaseCloudProvider, ProviderApiError
from rain.ai.providers.gemini import GeminiProvider
from rain.ai.providers.groq import GroqProvider
from rain.ai.providers.openrouter import OpenRouterProvider
from rain.ai.pulse import PulseMonitor
from rain.ai.quota import QuotaManager
from rain.core.config import RainSettings, get_secret_value


class FailoverAttempt(BaseModel):
    """Audit record of a single provider attempt during gateway execution."""

    provider_id: str
    model_id: str
    success: bool
    latency_ms: float = 0.0
    error: str = ""


class GatewayResult(BaseModel):
    """Gateway response including failover audit trail and cache hit indicator."""

    response: InferenceResponse
    cache_hit: bool = False
    attempts: list[FailoverAttempt] = Field(default_factory=list)


class AllFreeProvidersExhaustedError(RuntimeError):
    """Raised when every authorized free provider fails or is exhausted (no paid fallback)."""

    def __init__(self, attempts: list[FailoverAttempt]) -> None:
        self.attempts = attempts
        summary = "; ".join(f"{a.provider_id}/{a.model_id}: {a.error}" for a in attempts)
        super().__init__(f"All authorized free providers failed or exhausted: {summary}")


class RainCloudGateway:
    """Coordinates Firewall, Quota, Pulse circuit breakers, Cache, and Free Failover."""

    def __init__(
        self,
        settings: RainSettings,
        *,
        firewall: ZeroCostFirewall | None = None,
        quota: QuotaManager | None = None,
        pulse: PulseMonitor | None = None,
        cache: InferenceCache | None = None,
        cost_tracker: CostUsageTracker | None = None,
    ) -> None:
        self.settings = settings
        self.firewall = firewall or ZeroCostFirewall(settings)
        self.quota = quota or QuotaManager()
        self.pulse = pulse or PulseMonitor()
        self.cache = cache or InferenceCache(settings.workspace_root / ".rain" / "inference_cache.db")
        self.cost_tracker = cost_tracker or CostUsageTracker(settings.workspace_root / ".rain" / "usage.db")
        self.providers: dict[str, BaseCloudProvider] = {}

        if settings.allow_cloud_inference:
            groq_key = get_secret_value("GROQ_API_KEY", workspace_root=settings.workspace_root)
            gemini_key = get_secret_value("GEMINI_API_KEY", workspace_root=settings.workspace_root)
            openrouter_key = get_secret_value("OPENROUTER_API_KEY", workspace_root=settings.workspace_root)

            self.providers["groq"] = GroqProvider(api_key=groq_key, firewall=self.firewall)
            self.providers["gemini"] = GeminiProvider(api_key=gemini_key, firewall=self.firewall)
            self.providers["openrouter"] = OpenRouterProvider(api_key=openrouter_key, firewall=self.firewall)

    def execute_with_failover(
        self,
        candidates: list[tuple[str, str]],
        request_template: InferenceRequest,
        *,
        project_id: str = "global",
        use_cache: bool = True,
        cancel_event: threading.Event | None = None,
    ) -> GatewayResult:
        """Attempt candidates [(provider_id, model_id), ...] in order; never fall back to paid."""
        attempts: list[FailoverAttempt] = []

        for provider_id, model_id in candidates:
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("Gateway execution cancelled.")

            provider = self.providers.get(provider_id)
            if provider is None or not provider.has_api_key:
                attempts.append(
                    FailoverAttempt(
                        provider_id=provider_id,
                        model_id=model_id,
                        success=False,
                        error="Provider unconfigured or missing API key.",
                    )
                )
                continue

            can_try, pulse_msg = self.pulse.can_attempt(provider_id)
            if not can_try:
                attempts.append(FailoverAttempt(provider_id=provider_id, model_id=model_id, success=False, error=pulse_msg))
                continue

            exhausted, q_msg = self.quota.is_exhausted(provider_id)
            if exhausted:
                attempts.append(FailoverAttempt(provider_id=provider_id, model_id=model_id, success=False, error=q_msg))
                continue

            req = request_template.model_copy(deep=True)
            req.provider_id = provider_id
            req.model_id = model_id

            cache_key = compute_request_fingerprint(
                req,
                provider_id=provider_id,
                project_id=project_id,
                policy_signature=self.settings.ai_mode,
            )
            if use_cache:
                cached = self.cache.get(cache_key, project_id=project_id)
                if cached is not None and ((cached.content or "").strip() or cached.tool_calls):
                    attempts.append(FailoverAttempt(provider_id=provider_id, model_id=model_id, success=True, latency_ms=0.0))
                    return GatewayResult(response=cached, cache_hit=True, attempts=attempts)

            t0 = time.monotonic()
            try:
                resp = provider.generate(req, cancel_event=cancel_event)
                lat_ms = round((time.monotonic() - t0) * 1000.0, 2)
                if not (resp.content or "").strip() and not resp.tool_calls:
                    attempts.append(
                        FailoverAttempt(
                            provider_id=provider_id,
                            model_id=resp.model_id,
                            success=False,
                            latency_ms=lat_ms,
                            error=(
                                f"Empty visible output (finish_reason={resp.finish_reason}, "
                                f"reasoning_tokens={resp.usage.reasoning_tokens}); failing over."
                            ),
                        )
                    )
                    continue
                self.pulse.record_success(provider_id, lat_ms)
                self.quota.record_request(
                    provider_id,
                    input_tokens=resp.usage.prompt_tokens or 0,
                    output_tokens=resp.usage.completion_tokens or 0,
                    snapshot=provider.last_rate_limit,
                )
                self.cost_tracker.record_usage(
                    UsageRecord(
                        provider_id=resp.provider_id,
                        model_id=resp.model_id,
                        is_local=False,
                        cost_classification=resp.cost_classification,
                        prompt_tokens=resp.usage.prompt_tokens,
                        completion_tokens=resp.usage.completion_tokens,
                        total_tokens=resp.usage.total_tokens,
                        duration_ms=resp.usage.latency_ms,
                        free_tier_conditions="Verified zero-cost cloud free tier",
                        known_monetary_charge_usd=0.0,
                    )
                )
                if use_cache:
                    self.cache.put(cache_key, project_id=project_id, response=resp)
                attempts.append(
                    FailoverAttempt(provider_id=provider_id, model_id=resp.model_id, success=True, latency_ms=lat_ms)
                )
                return GatewayResult(response=resp, cache_hit=False, attempts=attempts)
            except ProviderApiError as exc:
                lat_ms = round((time.monotonic() - t0) * 1000.0, 2)
                self.pulse.record_failure(provider_id, is_rate_limit=exc.is_rate_limit)
                if exc.is_rate_limit:
                    retry_s = exc.rate_limit.retry_after_seconds if exc.rate_limit else None
                    self.quota.mark_rate_limited(provider_id, retry_after_seconds=retry_s)
                attempts.append(
                    FailoverAttempt(provider_id=provider_id, model_id=model_id, success=False, latency_ms=lat_ms, error=str(exc))
                )
            except Exception as exc:
                lat_ms = round((time.monotonic() - t0) * 1000.0, 2)
                is_timeout = "timeout" in str(exc).lower()
                self.pulse.record_failure(provider_id, is_timeout=is_timeout)
                attempts.append(
                    FailoverAttempt(provider_id=provider_id, model_id=model_id, success=False, latency_ms=lat_ms, error=str(exc))
                )

        raise AllFreeProvidersExhaustedError(attempts)
