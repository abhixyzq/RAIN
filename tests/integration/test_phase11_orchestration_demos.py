"""Integration tests for Phase 11 Checkpoint Resume, Failover Recovery, and Causal Execution."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from rain.ai.gateway import RainCloudGateway
from rain.ai.providers.base import CostClassification, InferenceResponse, UsageMetrics
from rain.core.config import RainSettings
from rain.media.assets import compute_full_sha256
from rain.media.ffmpeg import FfmpegRunner
from rain.orchestration.schemas import ProductionObjective, ProductionRequest
from rain.orchestration.supervisor import RainSupervisor


def test_phase11_interrupt_resume_failover_and_causal_manifest(tmp_path: Path) -> None:
    runner = FfmpegRunner()
    v1 = tmp_path / "src1.mp4"
    v2 = tmp_path / "src2.mp4"
    for vp, col in [(v1, "0x204060"), (v2, "0x604020")]:
        runner.run_ffmpeg(
            ["-y", "-f", "lavfi", "-i", f"color=c={col}:size=640x360:rate=15:duration=2.5", "-c:v", "libx264", str(vp)],
            output_path=vp,
            timeout=30.0,
        )
    hashes_before = {p: compute_full_sha256(p) for p in (v1, v2)}

    settings = RainSettings(workspace_root=tmp_path, allow_cloud_inference=True, ai_mode="FREE_ONLY")
    gw = RainCloudGateway(settings=settings)

    bad_prov = MagicMock()
    bad_prov.has_api_key = True
    bad_prov.last_rate_limit = None
    bad_prov.generate.return_value = InferenceResponse(
        model_id="empty-m", provider_id="openrouter", content="", usage=UsageMetrics(completion_tokens=200, reasoning_tokens=200),
        cost_classification=CostClassification.FREE_TIER_VERIFIED, finish_reason="length",
    )

    good_prov = MagicMock()
    good_prov.has_api_key = True
    good_prov.last_rate_limit = None
    good_prov.generate.return_value = InferenceResponse(
        model_id="good-m",
        provider_id="groq",
        content=(
            '{"theme": "Warm Luxury", "pacing_style": "calm", "shot_order_indices": [1, 0], '
            '"shot_duration_sec": 2.0, "title_text": "GOLD TITLE", "title_color_rgba": [245, 200, 66, 255], '
            '"color_grade_prompt": "Warm cinematic highlights", "transition_type": "crossfade", '
            '"particle_count": 12, "music_gain_db": -9.0, "closing_text": "RAIN"}'
        ),
        usage=UsageMetrics(prompt_tokens=80, completion_tokens=90, total_tokens=170),
        cost_classification=CostClassification.FREE_TIER_VERIFIED,
    )
    gw.providers = {"openrouter": bad_prov, "groq": good_prov}

    sup = RainSupervisor(settings=settings, gateway=gw, checkpoint_db=tmp_path / "orch.db", runner=runner)
    req = ProductionRequest(
        project_id="p11_test",
        project_dir=str(tmp_path / "out"),
        source_video_paths=[str(v1), str(v2)],
        objective=ProductionObjective(prompt="Warm luxury ad", target_duration_seconds=5.5, target_width=640, target_height=360, fps=15),
    )

    # 1. Interrupt after footage_analysis
    partial = sup.execute_production(req, candidates=[("openrouter", "empty-m"), ("groq", "good-m")], interrupt_after_task="footage_analysis")
    assert partial.state == "PARTIALLY_COMPLETED"

    # 2. Resume from checkpoint & complete production
    manifest = sup.execute_production(req, candidates=[("openrouter", "empty-m"), ("groq", "good-m")], resume_workflow_id=partial.workflow_id)
    assert manifest.state == "VERIFIED"
    assert manifest.plan is not None and manifest.plan.title_text == "GOLD TITLE"
    assert manifest.verification is not None and manifest.verification.valid is True
    assert manifest.verification.source_integrity_preserved is True
    assert any(d.origin == "AI_GENERATED" and d.parameter == "title_text" for d in manifest.decisions)
    for p, h in hashes_before.items():
        assert compute_full_sha256(p) == h
