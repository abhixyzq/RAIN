"""Unit tests for Phase 03.2 Cloud Gateway, Firewall, Quota, Pulse, Cache, Router, and Nexus."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from rain.ai.cache import InferenceCache, compute_request_fingerprint
from rain.ai.firewall import FirewallCheckRequest, FirewallStatus, ZeroCostFirewall
from rain.ai.gateway import AllFreeProvidersExhaustedError, RainCloudGateway
from rain.ai.model_hub import ModelHub
from rain.ai.nexus import MultimodalPrepRequest, NexusOrchestrator
from rain.ai.providers.base import CostClassification, InferenceRequest, InferenceResponse, UsageMetrics
from rain.ai.providers.cloud_base import DiscoveredCloudModel, ProviderApiError, parse_rate_limit_headers
from rain.ai.providers.gemini import GeminiProvider
from rain.ai.providers.groq import GroqProvider
from rain.ai.providers.openrouter import OpenRouterProvider
from rain.ai.pulse import CircuitState, PulseMonitor
from rain.ai.quota import QuotaManager, compute_backoff_seconds
from rain.ai.router import ModelRouter, RoutingCategory, RoutingPolicy, RoutingTask
from rain.ai.structured import (
    CreativeConstraints,
    CreativeIntent,
    EditingInstruction,
    EditingPlan,
    validate_plan_against_project,
)
from rain.core.config import RainSettings
from rain.core.logging import redact_secrets
from rain.timeline.models import MediaReference
from rain.timeline.persistence import create_project


def _cloud_settings(tmp_path: Path) -> RainSettings:
    return RainSettings(
        workspace_root=tmp_path,
        allow_cloud_inference=True,
        allow_paid_api=False,
        allow_paid_fallback=False,
        allow_external_media_upload=False,
        ai_mode="FREE_ONLY",
    )


def test_firewall_all_fail_closed_states(tmp_path: Path) -> None:
    fw = ZeroCostFirewall(_cloud_settings(tmp_path), verification_ttl_seconds=60.0)

    # 1. Valid verified free model
    ok = fw.evaluate(
        FirewallCheckRequest(
            provider_id="groq",
            model_id="openai/gpt-oss-20b",
            endpoint_url="https://api.groq.com/openai/v1",
            cost_classification=CostClassification.FREE_TIER_VERIFIED,
            pricing_known=True,
            input_price_per_token=0.0,
            output_price_per_token=0.0,
            account_eligible=True,
        ),
        use_cache=False,
    )
    assert ok.allowed is True and ok.status == FirewallStatus.FREE_MODEL_VERIFIED

    # 2. Unknown pricing blocked
    unk = fw.evaluate(
        FirewallCheckRequest(
            provider_id="openrouter",
            model_id="some/model",
            endpoint_url="https://openrouter.ai/api/v1",
            cost_classification=CostClassification.FREE_TIER_VERIFIED,
            pricing_known=False,
            account_eligible=True,
        ),
        use_cache=False,
    )
    assert unk.allowed is False and unk.status == FirewallStatus.UNKNOWN_PRICING_BLOCKED

    # 3. Paid model blocked
    paid = fw.evaluate(
        FirewallCheckRequest(
            provider_id="openrouter",
            model_id="paid/model:free",
            endpoint_url="https://openrouter.ai/api/v1",
            cost_classification=CostClassification.FREE_TIER_VERIFIED,
            pricing_known=True,
            input_price_per_token=0.0001,
            output_price_per_token=0.0002,
            account_eligible=True,
        ),
        use_cache=False,
    )
    assert paid.allowed is False and paid.status == FirewallStatus.PAID_MODEL_BLOCKED

    # 4. SSRF untrusted endpoint blocked
    ssrf = fw.evaluate(
        FirewallCheckRequest(
            provider_id="groq",
            model_id="m",
            endpoint_url="https://evil.example.com/v1",
            cost_classification=CostClassification.FREE_TIER_VERIFIED,
            pricing_known=True,
            input_price_per_token=0.0,
            output_price_per_token=0.0,
            account_eligible=True,
        ),
        use_cache=False,
    )
    assert ssrf.allowed is False and ssrf.status == FirewallStatus.PRIVACY_RESTRICTION

    # 5. Media upload blocked
    media = fw.evaluate(
        FirewallCheckRequest(
            provider_id="gemini",
            model_id="gemini-2.5-flash",
            endpoint_url="https://generativelanguage.googleapis.com/v1beta",
            cost_classification=CostClassification.FREE_TIER_VERIFIED,
            pricing_known=True,
            input_price_per_token=0.0,
            output_price_per_token=0.0,
            account_eligible=True,
            has_media_upload=True,
        ),
        use_cache=False,
    )
    assert media.allowed is False and media.status == FirewallStatus.PRIVACY_RESTRICTION

    # 6. Quota exhausted & Provider unavailable & Billing unverified
    assert (
        fw.evaluate(
            FirewallCheckRequest(
                provider_id="groq",
                model_id="m",
                endpoint_url="https://api.groq.com/openai/v1",
                cost_classification=CostClassification.FREE_TIER_VERIFIED,
                quota_exhausted=True,
            ),
            use_cache=False,
        ).status
        == FirewallStatus.QUOTA_EXHAUSTED
    )
    assert (
        fw.evaluate(
            FirewallCheckRequest(
                provider_id="groq",
                model_id="m",
                endpoint_url="https://api.groq.com/openai/v1",
                cost_classification=CostClassification.FREE_TIER_VERIFIED,
                provider_available=False,
            ),
            use_cache=False,
        ).status
        == FirewallStatus.PROVIDER_UNAVAILABLE
    )
    assert (
        fw.evaluate(
            FirewallCheckRequest(
                provider_id="gemini",
                model_id="m",
                endpoint_url="https://generativelanguage.googleapis.com/v1beta",
                cost_classification=CostClassification.UNVERIFIED_CLOUD,
                pricing_known=True,
                input_price_per_token=0.0,
                output_price_per_token=0.0,
                account_eligible=True,
            ),
            use_cache=False,
        ).status
        == FirewallStatus.BILLING_STATUS_UNVERIFIED
    )


def test_secret_redaction_for_cloud_key_prefixes() -> None:
    raw = "Error using gsk_1234567890abcdef and AIzaSyA1234567890abcdef and sk-or-v1-abcdef1234567890"
    masked = redact_secrets(raw)
    assert "gsk_1234567890abcdef" not in masked
    assert "AIzaSyA1234567890abcdef" not in masked
    assert "sk-or-v1-abcdef1234567890" not in masked


def test_provider_adapters_payloads_and_cancellation(tmp_path: Path) -> None:
    fw = ZeroCostFirewall(_cloud_settings(tmp_path))
    groq = GroqProvider(api_key="gsk_test", firewall=fw)
    gemini = GeminiProvider(api_key="AIza_test", firewall=fw)
    openrouter = OpenRouterProvider(api_key="sk-or-test", firewall=fw)

    or_payload = openrouter._build_payload(InferenceRequest(model_id="openrouter/free", prompt="hi"), stream=False)
    assert or_payload["provider"]["allow_fallbacks"] is False

    gem_payload = gemini._build_payload(
        InferenceRequest(model_id="gemini-2.5-flash", prompt="hi", json_schema={"type": "object"}),
    )
    assert gem_payload["generationConfig"]["responseMimeType"] == "application/json"

    with pytest.raises(PermissionError, match="External audio upload"):
        groq.prepare_speech_transcription_interface(Path("audio.wav"))

    ev = threading.Event()
    ev.set()
    with pytest.raises(RuntimeError, match="cancelled"):
        groq.generate(InferenceRequest(model_id="openai/gpt-oss-20b", prompt="hi"), cancel_event=ev)

    snap = parse_rate_limit_headers(
        {"x-ratelimit-remaining-requests": "29", "x-ratelimit-remaining-tokens": "7500", "retry-after": "2.5"}
    )
    assert snap.remaining_requests == 29
    assert snap.retry_after_seconds == 2.5


def test_quota_pulse_circuit_breaker_and_cache_isolation(tmp_path: Path) -> None:
    qm = QuotaManager()
    qm.mark_rate_limited("groq", retry_after_seconds=5.0)
    exhausted, _ = qm.is_exhausted("groq")
    assert exhausted is True
    assert compute_backoff_seconds(1, retry_after=2.0) == 2.0

    pulse = PulseMonitor(failure_threshold=2, recovery_seconds=0.05)
    assert pulse.can_attempt("groq")[0] is True
    pulse.record_failure("groq", is_rate_limit=True)
    pulse.record_failure("groq", is_timeout=True)
    assert pulse._get("groq").circuit_state == CircuitState.OPEN
    assert pulse.can_attempt("groq")[0] is False
    time.sleep(0.06)
    assert pulse.can_attempt("groq")[0] is True
    assert pulse._get("groq").circuit_state == CircuitState.HALF_OPEN
    pulse.record_success("groq", 120.0)
    assert pulse._get("groq").circuit_state == CircuitState.CLOSED

    cache = InferenceCache(tmp_path / "cache.db")
    req = InferenceRequest(model_id="m", prompt="hello")
    key_a = compute_request_fingerprint(req, provider_id="groq", project_id="proj-a")
    resp = InferenceResponse(
        model_id="m",
        provider_id="groq",
        content="cached reply",
        cost_classification=CostClassification.FREE_TIER_VERIFIED,
    )
    cache.put(key_a, project_id="proj-a", response=resp)
    assert cache.get(key_a, project_id="proj-a") is not None
    assert cache.get(key_a, project_id="proj-b") is None  # Project isolation
    assert cache.invalidate_project("proj-a") == 1


def test_gateway_mocked_failover_and_nexus_validation(tmp_path: Path) -> None:
    settings = _cloud_settings(tmp_path)
    gw = RainCloudGateway(settings)

    # Mock Groq hitting 429 rate-limit, Gemini succeeding (clearly mocked, NOT live inference)
    mock_groq = MagicMock()
    mock_groq.has_api_key = True
    mock_groq.last_rate_limit = None
    mock_groq.generate.side_effect = ProviderApiError("groq", "429", status_code=429, is_rate_limit=True)

    plan_json = EditingPlan(
        plan_id="p1",
        intent=CreativeIntent(
            goal="Product ad",
            constraints=CreativeConstraints(target_duration_seconds=30.0),
        ),
        instructions=[
            EditingInstruction(step_index=1, operation="add_clip", target_id="nonexistent_asset", notes="bad ref")
        ],
    ).model_dump_json()

    mock_gemini = MagicMock()
    mock_gemini.has_api_key = True
    mock_gemini.last_rate_limit = None
    mock_gemini.generate.return_value = InferenceResponse(
        model_id="gemini-2.5-flash",
        provider_id="gemini",
        content=plan_json,
        usage=UsageMetrics(prompt_tokens=10, completion_tokens=20, total_tokens=30, latency_ms=100.0),
        cost_classification=CostClassification.FREE_TIER_VERIFIED,
    )

    gw.providers["groq"] = mock_groq
    gw.providers["gemini"] = mock_gemini

    res = gw.execute_with_failover(
        [("groq", "openai/gpt-oss-20b"), ("gemini", "gemini-2.5-flash")],
        InferenceRequest(model_id="x", prompt="plan"),
        project_id="proj-1",
        use_cache=False,
    )
    assert res.response.provider_id == "gemini"
    assert len(res.attempts) == 2
    assert res.attempts[0].success is False and res.attempts[1].success is True

    # Validate plan against real Phase 02 project -> catches nonexistent asset & duration shortfall
    proj, _ = create_project("Demo", tmp_path / "projects")
    proj.media_references.append(MediaReference(asset_id="a1", file_path="v1.mp4", media_type="video", duration_seconds=4.5))
    val = validate_plan_against_project(EditingPlan.model_validate_json(plan_json), proj)
    assert val.valid is False
    assert any("nonexistent_asset" in e for e in val.errors)
    assert any("exceeds available raw video footage" in w for w in val.warnings)

    # All providers exhausted raises AllFreeProvidersExhaustedError (no paid fallback)
    mock_gemini.generate.side_effect = ProviderApiError("gemini", "429", status_code=429, is_rate_limit=True)
    with pytest.raises(AllFreeProvidersExhaustedError):
        gw.execute_with_failover([("gemini", "gemini-2.5-flash")], InferenceRequest(model_id="x", prompt="test"))


def test_model_hub_cloud_upsert_router_and_multimodal_guard(tmp_path: Path) -> None:
    hub = ModelHub(tmp_path / "hub.db")
    dm = DiscoveredCloudModel(
        provider_id="groq",
        model_id="openai/gpt-oss-20b",
        display_name="GPT-OSS 20B",
        context_length=131072,
        supports_structured_output=True,
        supports_tool_calling=True,
        supports_reasoning=True,
        pricing_known=True,
        input_price_per_token=0.0,
        output_price_per_token=0.0,
        cost_classification=CostClassification.FREE_TIER_VERIFIED,
        account_eligible=True,
    )
    rec = hub.upsert_cloud_model(dm)
    hub.append_benchmark(rec.model_id, {"latency_ms": 200.0})
    rec2 = hub.upsert_cloud_model(dm)
    assert len(rec2.benchmark_history) == 1  # History preserved

    router = ModelRouter()
    decision = router.route(
        RoutingTask(category=RoutingCategory.FAST_RESPONSE, requires_structured_output=True, allow_cloud=True),
        hub.list_models(),
        policy=RoutingPolicy.FREE_ONLY,
    )
    assert decision.blocked is False
    assert decision.selected_model_id == "groq/openai/gpt-oss-20b"

    # Multimodal upload guard
    prep = MultimodalPrepRequest(project_id="p1", sampled_frame_paths=["frame1.png"], user_upload_consent=False)
    with pytest.raises(PermissionError, match="External media upload is disabled"):
        prep.assert_upload_authorized(_cloud_settings(tmp_path))
