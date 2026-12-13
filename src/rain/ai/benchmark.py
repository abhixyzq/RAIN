"""Reproducible local AI benchmark engine distinguishing measured vs unverified results."""

from __future__ import annotations

import platform
import time
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

from rain.ai.providers.base import ChatMessage, InferenceProvider, InferenceRequest
from rain.ai.structured import CreativeIntent, extract_json_object
from rain.system.hardware import detect_hardware


class BenchmarkCase(BaseModel):
    """Single representative benchmark prompt."""

    case_id: str
    category: Literal[
        "english_instruction",
        "hindi_understanding",
        "hinglish_understanding",
        "structured_json",
        "editing_intent",
        "tool_call_format",
    ]
    prompt: str
    expected_keywords: list[str] = Field(default_factory=list)
    expect_json: bool = False


DEFAULT_BENCHMARK_CASES: list[BenchmarkCase] = [
    BenchmarkCase(
        case_id="en_instruction",
        category="english_instruction",
        prompt="Summarize in one sentence why non-destructive video editing preserves original footage.",
        expected_keywords=["original", "preserve"],
    ),
    BenchmarkCase(
        case_id="hi_understanding",
        category="hindi_understanding",
        prompt="इस वाक्य का अर्थ एक पंक्ति में लिखें: 'सही गति और संगीत वीडियो को प्रभावशाली बनाते हैं।'",
        expected_keywords=["गति", "संगीत"],
    ),
    BenchmarkCase(
        case_id="hinglish_understanding",
        category="hinglish_understanding",
        prompt="Reply in one short line: 'Is video me fast cuts aur upbeat BGM chahiye.' What pacing is requested?",
        expected_keywords=["fast"],
    ),
    BenchmarkCase(
        case_id="structured_intent",
        category="editing_intent",
        prompt=(
            "Return ONLY JSON matching CreativeIntent for: "
            "'Create an energetic 30s product promo with Hindi narration.'"
        ),
        expect_json=True,
    ),
]


class BenchmarkCaseResult(BaseModel):
    """Measured outcome of a single benchmark case."""

    case_id: str
    category: str
    latency_ms: float
    tokens_per_second: float | None = None
    json_valid: bool | None = None
    passed: bool
    error: str = ""


class ModelBenchmarkReport(BaseModel):
    """Reproducible benchmark report with explicit measurement status."""

    model_id: str
    provider_id: str
    measurement_status: Literal["measured", "unverified", "blocked"]
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    hardware_summary: dict[str, object] = Field(default_factory=dict)
    startup_ms: float | None = None
    avg_latency_ms: float | None = None
    avg_tokens_per_second: float | None = None
    structured_validity_rate: float | None = None
    overall_pass_rate: float | None = None
    cases: list[BenchmarkCaseResult] = Field(default_factory=list)
    notes: str = ""


def run_model_benchmark(
    provider: InferenceProvider,
    model_id: str,
    *,
    cases: list[BenchmarkCase] | None = None,
) -> ModelBenchmarkReport:
    """Run reproducible benchmark cases against a live provider/model."""
    hw = detect_hardware()
    hw_summary = {
        "os": f"{hw.os_name} {hw.os_release}",
        "cpu": hw.cpu.model,
        "total_ram_gb": hw.memory.total_gb,
        "available_ram_gb": hw.memory.available_gb,
        "python": platform.python_version(),
    }

    health = provider.health_check()
    if not health.available or model_id not in health.installed_models:
        return ModelBenchmarkReport(
            model_id=model_id,
            provider_id=provider.provider_id,
            measurement_status="unverified",
            hardware_summary=hw_summary,
            notes=(
                f"Cannot measure: provider '{provider.provider_id}' available={health.available}, "
                f"model '{model_id}' installed={model_id in health.installed_models}."
            ),
        )

    bench_cases = cases or DEFAULT_BENCHMARK_CASES
    results: list[BenchmarkCaseResult] = []
    startup_start = time.monotonic()

    for idx, case in enumerate(bench_cases):
        req = InferenceRequest(
            model_id=model_id,
            provider_id=provider.provider_id,
            messages=[ChatMessage(role="user", content=case.prompt)],
            json_schema=CreativeIntent.model_json_schema() if case.expect_json else None,
            temperature=0.0,
            max_tokens=1024,
        )
        t0 = time.monotonic()
        try:
            resp = provider.generate(req)
            lat_ms = round((time.monotonic() - t0) * 1000.0, 2)
            tps = None
            if resp.usage.completion_tokens and lat_ms > 0:
                tps = round(resp.usage.completion_tokens / (lat_ms / 1000.0), 2)

            json_ok = None
            passed = True
            if case.expect_json:
                try:
                    data = extract_json_object(resp.content)
                    CreativeIntent.model_validate(data)
                    json_ok = True
                except Exception:
                    json_ok = False
                    passed = False
            elif case.expected_keywords:
                low = resp.content.lower()
                passed = any(kw.lower() in low for kw in case.expected_keywords)

            results.append(
                BenchmarkCaseResult(
                    case_id=case.case_id,
                    category=case.category,
                    latency_ms=lat_ms,
                    tokens_per_second=tps,
                    json_valid=json_ok,
                    passed=passed,
                )
            )
        except Exception as exc:
            results.append(
                BenchmarkCaseResult(
                    case_id=case.case_id,
                    category=case.category,
                    latency_ms=round((time.monotonic() - t0) * 1000.0, 2),
                    passed=False,
                    error=str(exc)[:200],
                )
            )
        if idx == 0:
            startup_ms = round((time.monotonic() - startup_start) * 1000.0, 2)

    latencies = [r.latency_ms for r in results]
    tps_vals = [r.tokens_per_second for r in results if r.tokens_per_second is not None]
    json_vals = [r.json_valid for r in results if r.json_valid is not None]

    return ModelBenchmarkReport(
        model_id=model_id,
        provider_id=provider.provider_id,
        measurement_status="measured",
        hardware_summary=hw_summary,
        startup_ms=startup_ms if results else None,
        avg_latency_ms=round(sum(latencies) / len(latencies), 2) if latencies else None,
        avg_tokens_per_second=round(sum(tps_vals) / len(tps_vals), 2) if tps_vals else None,
        structured_validity_rate=(
            round(sum(1 for j in json_vals if j) / len(json_vals), 2) if json_vals else None
        ),
        overall_pass_rate=round(sum(1 for r in results if r.passed) / len(results), 2) if results else None,
        cases=results,
    )
