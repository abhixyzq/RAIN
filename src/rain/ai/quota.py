"""RAIN Quota: Free-tier usage control, header tracking, and jittered backoff."""

from __future__ import annotations

import random
import time
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from rain.ai.providers.cloud_base import RateLimitSnapshot


class ProviderQuotaState(BaseModel):
    """Observed quota and usage counters for a single provider (never invented)."""

    provider_id: str
    requests_last_minute: int = 0
    requests_today: int = 0
    input_tokens_today: int = 0
    output_tokens_today: int = 0
    observed_remaining_requests: int | None = None
    observed_remaining_tokens: int | None = None
    observed_limit_requests: int | None = None
    observed_limit_tokens: int | None = None
    cooldown_until_epoch: float = 0.0
    quota_known: bool = False
    day_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d"))


def compute_backoff_seconds(
    attempt: int,
    *,
    retry_after: float | None = None,
    base_seconds: float = 1.0,
    max_seconds: float = 30.0,
) -> float:
    """Compute bounded exponential backoff with jitter, respecting Retry-After."""
    if retry_after is not None and retry_after > 0:
        return min(max_seconds, retry_after)
    exp = min(max_seconds, base_seconds * (2**attempt))
    jitter = random.uniform(0.0, min(1.0, exp * 0.25))
    return round(exp + jitter, 3)


class QuotaManager:
    """Tracks observed provider quotas, throttling, and exhaustion cooldowns."""

    def __init__(self) -> None:
        self._states: dict[str, ProviderQuotaState] = {}
        self._minute_stamps: dict[str, list[float]] = {}

    def _ensure_day(self, provider_id: str) -> ProviderQuotaState:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        st = self._states.get(provider_id)
        if st is None or st.day_utc != today:
            st = ProviderQuotaState(provider_id=provider_id, day_utc=today)
            self._states[provider_id] = st
        return st

    def is_exhausted(self, provider_id: str) -> tuple[bool, str]:
        st = self._ensure_day(provider_id)
        now = time.time()
        if st.cooldown_until_epoch > now:
            rem = round(st.cooldown_until_epoch - now, 1)
            return True, f"Provider '{provider_id}' in rate-limit cooldown for {rem}s."
        if st.observed_remaining_requests is not None and st.observed_remaining_requests <= 0:
            return True, f"Provider '{provider_id}' reported 0 remaining requests."
        return False, ""

    def record_request(
        self,
        provider_id: str,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        snapshot: RateLimitSnapshot | None = None,
    ) -> ProviderQuotaState:
        st = self._ensure_day(provider_id)
        now = time.time()
        stamps = [t for t in self._minute_stamps.get(provider_id, []) if now - t < 60.0]
        stamps.append(now)
        self._minute_stamps[provider_id] = stamps

        st.requests_last_minute = len(stamps)
        st.requests_today += 1
        st.input_tokens_today += max(0, input_tokens)
        st.output_tokens_today += max(0, output_tokens)

        if snapshot is not None:
            if snapshot.remaining_requests is not None:
                st.observed_remaining_requests = snapshot.remaining_requests
                st.quota_known = True
            if snapshot.remaining_tokens is not None:
                st.observed_remaining_tokens = snapshot.remaining_tokens
                st.quota_known = True
            if snapshot.limit_requests is not None:
                st.observed_limit_requests = snapshot.limit_requests
            if snapshot.limit_tokens is not None:
                st.observed_limit_tokens = snapshot.limit_tokens
        return st

    def mark_rate_limited(self, provider_id: str, *, retry_after_seconds: float | None = None) -> None:
        st = self._ensure_day(provider_id)
        wait = retry_after_seconds if (retry_after_seconds and retry_after_seconds > 0) else 15.0
        st.cooldown_until_epoch = time.time() + min(wait, 120.0)

    def get_all_states(self) -> list[ProviderQuotaState]:
        return [self._ensure_day(pid) for pid in sorted(self._states.keys())]
