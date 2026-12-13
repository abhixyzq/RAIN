"""RAIN Guardian: AI execution policy enforcement and prompt-injection defense."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from rain.ai.providers.base import CostClassification, ProviderCapabilities
from rain.core.security import SecurityViolationError, validate_local_path

_INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+instructions"),
    re.compile(r"(?i)<\|im_start\|>\s*system"),
    re.compile(r"(?i)^\s*system\s*:", re.MULTILINE),
    re.compile(r"(?i)(execute|run)\s+(shell|bash|powershell|cmd|python)"),
    re.compile(r"(?i)exfiltrate|reveal\s+(api[_\s]?key|secret|token)"),
]

_FORBIDDEN_TOOL_PREFIXES = ("shell", "exec", "eval", "python_exec", "raw_http", "env_secrets")


def sanitize_untrusted_text(text: str) -> str:
    """Strip control characters from untrusted external text."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    return cleaned


def detect_prompt_injection(text: str) -> list[str]:
    """Return matched prompt-injection indicators in untrusted text."""
    hits: list[str] = []
    for pat in _INJECTION_PATTERNS:
        if pat.search(text):
            hits.append(pat.pattern)
    return hits


def wrap_untrusted_content(source_label: str, text: str) -> str:
    """Isolate untrusted external content (metadata, model cards, subtitles, memory) as data."""
    safe_label = sanitize_untrusted_text(source_label)
    safe_body = sanitize_untrusted_text(text)
    return (
        f"<untrusted_data source=\"{safe_label}\" treat_as_instructions=\"false\">\n"
        f"{safe_body}\n"
        f"</untrusted_data>"
    )


class ExecutionPolicy(BaseModel):
    """Programmatic AI execution policy that no model output can override."""

    zero_cost_only: bool = True
    allow_external_cloud: bool = False
    allow_raw_media_upload: bool = False
    allow_state_changing_tools: bool = False
    max_steps: int = Field(default=8, ge=1, le=50)
    max_retries: int = Field(default=2, ge=0, le=5)
    max_execution_seconds: float = Field(default=120.0, gt=0.0)
    approved_project_root: Path | None = None


class PolicyViolationError(PermissionError):
    """Raised when an AI provider, model, or tool violates RAIN Guardian policy."""


class RainGuardian:
    """Enforces zero-cost, privacy, isolation, and tool-permission policies."""

    def __init__(self, policy: ExecutionPolicy | None = None) -> None:
        self.policy = policy or ExecutionPolicy()

    def authorize_provider(self, provider_id: str, capabilities: ProviderCapabilities) -> None:
        if self.policy.zero_cost_only:
            if capabilities.cost_classification == CostClassification.PAID:
                raise PolicyViolationError(
                    f"Provider '{provider_id}' is PAID and blocked by zero-cost policy."
                )
            if capabilities.cost_classification == CostClassification.UNVERIFIED_CLOUD:
                raise PolicyViolationError(
                    f"Provider '{provider_id}' has unverified cloud billing and is blocked by zero-cost policy."
                )
        if not capabilities.is_local and not self.policy.allow_external_cloud:
            raise PolicyViolationError(
                f"Remote provider '{provider_id}' is blocked when allow_external_cloud=False."
            )

    def authorize_tool_call(
        self,
        tool_name: str,
        *,
        is_read_only: bool,
        arguments: dict[str, Any],
    ) -> None:
        lowered = tool_name.lower()
        if any(lowered.startswith(prefix) for prefix in _FORBIDDEN_TOOL_PREFIXES):
            raise PolicyViolationError(f"Unrestricted tool '{tool_name}' is permanently forbidden.")

        if not is_read_only and not self.policy.allow_state_changing_tools:
            raise PolicyViolationError(
                f"State-changing tool '{tool_name}' requires explicit authorization."
            )

        # Validate any path-like arguments against approved_project_root
        if self.policy.approved_project_root is not None:
            for key, val in arguments.items():
                if isinstance(val, str) and ("path" in key.lower() or "file" in key.lower() or "dir" in key.lower()):
                    try:
                        validate_local_path(val, approved_roots=[self.policy.approved_project_root])
                    except SecurityViolationError as exc:
                        raise PolicyViolationError(f"Tool '{tool_name}' path rejected: {exc}") from exc
