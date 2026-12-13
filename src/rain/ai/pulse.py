"""RAIN Pulse: Passive provider health monitoring and circuit breakers."""

from __future__ import annotations

import time
from enum import Enum

from pydantic import BaseModel


class CircuitState(str, Enum):
    """Circuit breaker states."""

    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class ProviderPulse(BaseModel):
    """Health & circuit-breaker telemetry for a provider."""

    provider_id: str
    authenticated: bool = False
    endpoint_available: bool = False
    available_models_count: int = 0
    last_latency_ms: float | None = None
    total_requests: int = 0
    recent_errors: int = 0
    rate_limit_events: int = 0
    timeout_events: int = 0
    last_success_epoch: float | None = None
    circuit_state: CircuitState = CircuitState.CLOSED
    circuit_opened_at_epoch: float | None = None


class PulseMonitor:
    """Tracks passive health metrics and enforces circuit breakers without wasting quota."""

    def __init__(self, *, failure_threshold: int = 3, recovery_seconds: float = 30.0) -> None:
        self.failure_threshold = failure_threshold
        self.recovery_seconds = recovery_seconds
        self._pulses: dict[str, ProviderPulse] = {}

    def _get(self, provider_id: str) -> ProviderPulse:
        if provider_id not in self._pulses:
            self._pulses[provider_id] = ProviderPulse(provider_id=provider_id)
        return self._pulses[provider_id]

    def can_attempt(self, provider_id: str) -> tuple[bool, str]:
        pulse = self._get(provider_id)
        if pulse.circuit_state == CircuitState.CLOSED:
            return True, ""
        if pulse.circuit_state == CircuitState.OPEN:
            elapsed = time.time() - (pulse.circuit_opened_at_epoch or 0.0)
            if elapsed >= self.recovery_seconds:
                pulse.circuit_state = CircuitState.HALF_OPEN
                return True, "Circuit HALF_OPEN for probe."
            return False, f"Circuit OPEN for '{provider_id}' ({round(self.recovery_seconds - elapsed, 1)}s remaining)."
        return True, ""

    def record_discovery(self, provider_id: str, *, authenticated: bool, available: bool, models_count: int) -> None:
        pulse = self._get(provider_id)
        pulse.authenticated = authenticated
        pulse.endpoint_available = available
        pulse.available_models_count = models_count

    def record_success(self, provider_id: str, latency_ms: float) -> None:
        pulse = self._get(provider_id)
        pulse.total_requests += 1
        pulse.recent_errors = 0
        pulse.last_latency_ms = latency_ms
        pulse.last_success_epoch = time.time()
        pulse.endpoint_available = True
        pulse.circuit_state = CircuitState.CLOSED
        pulse.circuit_opened_at_epoch = None

    def record_failure(self, provider_id: str, *, is_rate_limit: bool = False, is_timeout: bool = False) -> None:
        pulse = self._get(provider_id)
        pulse.total_requests += 1
        pulse.recent_errors += 1
        if is_rate_limit:
            pulse.rate_limit_events += 1
        if is_timeout:
            pulse.timeout_events += 1
        if pulse.recent_errors >= self.failure_threshold:
            pulse.circuit_state = CircuitState.OPEN
            pulse.circuit_opened_at_epoch = time.time()

    def snapshot(self) -> list[ProviderPulse]:
        return [self._pulses[k] for k in sorted(self._pulses.keys())]
