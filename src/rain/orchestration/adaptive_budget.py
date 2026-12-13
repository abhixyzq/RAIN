"""Adaptive Token Budgeting & Robust Structured JSON Extraction (Fixes Phase 10 Empty-Output Defect)."""

from __future__ import annotations

import json
import re
from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)


def compute_adaptive_token_budget(
    *,
    schema_complexity: str = "medium",
    is_reasoning_model: bool = False,
    retry_attempt: int = 0,
) -> dict[str, int]:
    """Allocate sufficient visible + reasoning token budget so reasoning models do not exhaust max_tokens."""
    base_visible = {"small": 350, "medium": 650, "large": 1200}.get(schema_complexity, 650)
    reasoning_headroom = 1000 if is_reasoning_model else 0
    retry_boost = retry_attempt * 600
    total = min(8192, base_visible + reasoning_headroom + retry_boost)
    return {
        "visible_output_tokens": base_visible,
        "reasoning_headroom_tokens": reasoning_headroom + retry_boost,
        "max_tokens": total,
    }


def extract_and_validate_json(raw_text: str, model_cls: type[T]) -> T:
    """Extract JSON from raw or markdown-fenced model output and validate with Pydantic."""
    txt = (raw_text or "").strip()
    if not txt:
        raise ValueError("Empty model output; cannot parse structured JSON.")

    m = _FENCE_RE.search(txt)
    if m:
        candidate = m.group(1)
    else:
        start = txt.find("{")
        end = txt.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("No JSON object found in model output.")
        candidate = txt[start : end + 1]

    data = json.loads(candidate)
    return model_cls.model_validate(data)
