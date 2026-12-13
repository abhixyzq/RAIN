"""Unit tests for Phase 03 providers, Model Hub, Hugging Face, cost tracking, resource manager, and router."""

from __future__ import annotations

from pathlib import Path

import pytest

from rain.ai.cost_tracker import CostUsageTracker, UsageRecord, assert_cost_policy
from rain.ai.huggingface import HuggingFaceClient
from rain.ai.model_hub import ModelHub, ModelRecord
from rain.ai.providers.base import (
    CostClassification,
    EmbeddingRequest,
    InferenceProvider,
    InferenceRequest,
    InferenceResponse,
    ProviderCapabilities,
    ProviderHealth,
    ProviderRegistry,
    UnsupportedProviderOperationError,
)
from rain.ai.providers.free_cloud import FreeCloudConfig, OptionalFreeCloudProvider
from rain.ai.resource_manager import AIResourceManager, ResourceBudget
from rain.ai.router import ModelRouter, RoutingPolicy, RoutingTask
from rain.core.security import SecurityViolationError


class _DummyLocalProvider(InferenceProvider):
    @property
    def provider_id(self) -> str:
        return "ollama"

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            text_generation=True,
            structured_generation=True,
            chat_completion=True,
            is_local=True,
            cost_classification=CostClassification.ZERO_LOCAL,
        )

    def health_check(self) -> ProviderHealth:
        return ProviderHealth(provider_id="ollama", available=True, installed_models=["qwen2.5:3b"])

    def generate(self, request: InferenceRequest, *, cancel_event=None) -> InferenceResponse:
        return InferenceResponse(
            model_id=request.model_id,
            provider_id="ollama",
            content="ok",
            cost_classification=CostClassification.ZERO_LOCAL,
        )


def test_provider_registry_and_unsupported_operation() -> None:
    reg = ProviderRegistry()
    prov = _DummyLocalProvider()
    reg.register(prov)
    assert reg.get("ollama").health_check().available is True

    with pytest.raises(UnsupportedProviderOperationError):
        prov.embed(EmbeddingRequest(model_id="qwen2.5:3b", texts=["hello"]))


def test_free_cloud_disabled_and_cost_policy_enforcement(tmp_path: Path) -> None:
    cloud = OptionalFreeCloudProvider(FreeCloudConfig(enabled=False, billing_verified_free=False))
    assert cloud.health_check().available is False
    with pytest.raises(PermissionError, match="disabled"):
        cloud.generate(InferenceRequest(model_id="test", prompt="hi"))

    with pytest.raises(PermissionError, match="PAID"):
        assert_cost_policy(CostClassification.PAID, free_only=True)
    with pytest.raises(PermissionError, match="UNVERIFIED_CLOUD"):
        assert_cost_policy(CostClassification.UNVERIFIED_CLOUD, free_only=True)

    tracker = CostUsageTracker(tmp_path / "usage.db")
    tracker.record_usage(
        UsageRecord(
            provider_id="ollama",
            model_id="qwen2.5:3b",
            is_local=True,
            cost_classification=CostClassification.ZERO_LOCAL,
            total_tokens=150,
        )
    )
    summary = tracker.summary()
    assert summary["total_requests"] == 1
    assert summary["known_software_api_charges_usd"] == 0.0


def test_model_hub_discovery_validation_and_non_deletion(tmp_path: Path) -> None:
    models_dir = tmp_path / "models"
    models_dir.mkdir()
    gguf = models_dir / "qwen2.5-3b-q4_k_m.gguf"
    gguf.write_bytes(b"GGUF_FAKE_WEIGHTS_FOR_TEST")

    hub = ModelHub(tmp_path / "hub.db")
    found = hub.discover_local_models(models_dir)
    assert len(found) == 1
    assert found[0].file_format == "gguf"

    validated = hub.validate_model_file(found[0].model_id, compute_hash=True)
    assert validated.verification_status == "verified"
    assert validated.sha256 is not None

    # Removing reference must NEVER delete model weights
    assert hub.remove_model_reference(found[0].model_id) is True
    assert gguf.is_file() is True

    # Missing file detection
    hub.register_model(
        ModelRecord(
            model_id="local/missing",
            name="missing.gguf",
            provider="local_file",
            local_path=str(models_dir / "missing.gguf"),
            installation_status="installed",
        )
    )
    checked = hub.validate_model_file("local/missing")
    assert checked.installation_status == "missing_file"


def test_huggingface_safety_and_approval_gates(tmp_path: Path) -> None:
    hf = HuggingFaceClient(allow_network=False)
    with pytest.raises(PermissionError, match="Network access is disabled"):
        hf.get_repo_metadata("Qwen/Qwen2.5-3B-Instruct-GGUF")

    with pytest.raises(SecurityViolationError, match="Unsafe or unsupported model format"):
        hf.plan_download("some/repo", "evil_model.pkl", tmp_path / "models")

    plan = hf.plan_download(
        "Qwen/Qwen2.5-3B-Instruct-GGUF",
        "qwen2.5-3b-instruct-q4_k_m.gguf",
        tmp_path / "models",
        estimated_size_bytes=1_900_000_000,
    )
    assert plan.approval_required is True
    with pytest.raises(PermissionError, match="explicit user approval"):
        hf.download_model(plan, approved=False)


def test_resource_manager_and_router_policies() -> None:
    mgr = AIResourceManager()
    budget = ResourceBudget(
        profile="integrated_gpu",
        total_ram_gb=15.69,
        available_ram_gb=4.5,
        safe_model_ram_budget_gb=3.75,
        free_disk_gb=100.0,
        cpu_thread_budget=8,
        recommended_max_context=8192,
        max_concurrent_models=1,
    )
    evicted = mgr.mark_loaded("m1", 2.0, max_resident=1)
    assert evicted == []
    evicted2 = mgr.mark_loaded("m2", 2.0, max_resident=1)
    assert evicted2 == ["m1"]

    candidates = [
        ModelRecord(
            model_id="ollama/qwen2.5:3b",
            name="Qwen2.5 3B",
            provider="ollama",
            estimated_ram_gb=3.2,
            supports_structured_output=True,
            languages=["en", "hi"],
            installation_status="installed",
            verification_status="verified",
        ),
        ModelRecord(
            model_id="ollama/qwen2.5:14b",
            name="Qwen2.5 14B",
            provider="ollama",
            estimated_ram_gb=10.5,
            supports_structured_output=True,
            languages=["en", "hi"],
            installation_status="installed",
        ),
        ModelRecord(
            model_id="free_cloud/remote",
            name="Remote Free",
            provider="free_cloud",
            estimated_ram_gb=0.0,
            supports_structured_output=True,
            languages=["en", "hi"],
            installation_status="installed",
        ),
    ]

    router = ModelRouter(mgr)
    decision = router.route(
        RoutingTask(required_languages=["en", "hi"], requires_structured_output=True, privacy_sensitive=True),
        candidates,
        policy=RoutingPolicy.RESOURCE_AWARE,
        budget=budget,
    )
    assert decision.blocked is False
    assert decision.selected_model_id == "ollama/qwen2.5:3b"
    assert len(decision.rejected_candidates) == 2

    # Unreachable requirements must report explicit blocker
    blocked = router.route(
        RoutingTask(requires_vision=True),
        candidates,
        policy=RoutingPolicy.LOCAL_ONLY,
        budget=budget,
    )
    assert blocked.blocked is True
    assert blocked.selected_model_id is None
