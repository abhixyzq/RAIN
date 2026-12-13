"""Unit tests for Phase 03.2 asset grounding fix, privacy gateway, index, jobs, and OCR/speech guards."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest

from rain.ai.structured import (
    CreativeIntent,
    EditingInstruction,
    EditingPlan,
    resolve_plan_asset_references,
    validate_plan_against_project,
)
from rain.core.config import RainSettings
from rain.timeline.models import MediaReference
from rain.timeline.persistence import create_project
from rain.vision.footage_index import FootageKnowledgeIndex, FootageSearchQuery, ShotRankingPriorities
from rain.vision.jobs import AnalysisJobEngine, AnalysisJobStatus
from rain.vision.object_analyzer import UninstalledObjectBackend
from rain.vision.privacy_gateway import MediaTransferScope, MultimodalPrivacyGateway
from rain.vision.schemas import (
    AnalysisProvenance,
    MediaIntelligenceReport,
    SceneAnalysis,
    ShotAnalysis,
    SpeechSegment,
    TextObservation,
    VisualQualityReport,
)
from rain.vision.text_analyzer import UninstalledOcrBackend, sanitize_text_observation
from rain.vision.transcript_analyzer import GroqWhisperPlaceholderBackend, sanitize_speech_segment


def test_asset_alias_resolution_and_ambiguity_rejection(tmp_path: Path) -> None:
    proj, _ = create_project("Alias Test", tmp_path / "projects")
    proj.media_references.append(
        MediaReference(asset_id="uuid-1", file_path="raw/clip_01_red.mp4", media_type="video", duration_seconds=2.0)
    )
    proj.media_references.append(
        MediaReference(asset_id="uuid-2", file_path="raw/a/dup.mp4", media_type="video", duration_seconds=2.0)
    )
    proj.media_references.append(
        MediaReference(asset_id="uuid-3", file_path="raw/b/dup.mp4", media_type="video", duration_seconds=2.0)
    )

    # Alias A1 and unique basename resolve cleanly
    plan_ok = EditingPlan(
        plan_id="p1",
        intent=CreativeIntent(goal="Ad"),
        instructions=[
            EditingInstruction(step_index=1, operation="add_clip", target_id="A1"),
            EditingInstruction(step_index=2, operation="trim_clip", target_id="clip_01_red.mp4"),
        ],
    )
    resolved, errs = resolve_plan_asset_references(plan_ok, proj)
    assert errs == []
    assert resolved.instructions[0].target_id == "uuid-1"
    assert resolved.instructions[1].target_id == "uuid-1"
    assert validate_plan_against_project(resolved, proj).valid is True

    # Ambiguous basename or unknown asset rejected without silent substitution
    plan_bad = EditingPlan(
        plan_id="p2",
        intent=CreativeIntent(goal="Ad"),
        instructions=[
            EditingInstruction(step_index=1, operation="add_clip", target_id="dup.mp4"),
            EditingInstruction(step_index=2, operation="add_clip", target_id="nonexistent.mp4"),
        ],
    )
    _, bad_errs = resolve_plan_asset_references(plan_bad, proj)
    assert len(bad_errs) == 2
    assert any("ambiguous" in e for e in bad_errs)
    assert any("unknown" in e for e in bad_errs)


def test_multimodal_privacy_gateway_scopes_and_defaults(tmp_path: Path) -> None:
    # Default denies all uploads
    gw_off = MultimodalPrivacyGateway(RainSettings(workspace_root=tmp_path, allow_external_media_upload=False))
    with pytest.raises(PermissionError, match="External media upload is disabled"):
        gw_off.authorize_transfer(
            project_id="p1", asset_id="a1", provider_id="gemini", operation="vision", media_type="frames", estimated_bytes=100
        )

    # Enabled + scoped grant: frames grant must NOT authorize proxy_video
    gw_on = MultimodalPrivacyGateway(RainSettings(workspace_root=tmp_path, allow_external_media_upload=True))
    gw_on.grant(
        MediaTransferScope(
            project_id="p1",
            asset_id="a1",
            provider_id="gemini",
            operation="vision",
            media_type="frames",
            max_transfer_bytes=1024,
            expires_at_epoch=time.time() + 60.0,
            user_confirmed=True,
        )
    )
    gw_on.authorize_transfer(
        project_id="p1", asset_id="a1", provider_id="gemini", operation="vision", media_type="frames", estimated_bytes=512
    )
    with pytest.raises(PermissionError, match="No active scoped transfer authorization"):
        gw_on.authorize_transfer(
            project_id="p1", asset_id="a1", provider_id="gemini", operation="vision", media_type="proxy_video", estimated_bytes=512
        )
    with pytest.raises(PermissionError, match="exceeds authorized max"):
        gw_on.authorize_transfer(
            project_id="p1", asset_id="a1", provider_id="gemini", operation="vision", media_type="frames", estimated_bytes=2048
        )


def test_footage_index_isolation_versioning_and_search(tmp_path: Path) -> None:
    idx = FootageKnowledgeIndex(tmp_path / "index.db")
    prov = AnalysisProvenance(method="deterministic_cv", model_id="test")
    rep1 = MediaIntelligenceReport(
        asset_id="a1",
        source_path="raw/product_closeup.mp4",
        source_fingerprint="fp1",
        duration_seconds=4.0,
        scenes=[
            SceneAnalysis(
                asset_id="a1",
                scene_index=0,
                start_seconds=0.0,
                end_seconds=4.0,
                duration_seconds=4.0,
                quality=VisualQualityReport(asset_id="a1", sharpness_score=0.9, exposure_score=0.85, overall_technical_score=0.88),
                shot=ShotAnalysis(asset_id="a1", start_seconds=0.0, end_seconds=4.0, shot_scale="close_up", b_roll_suitability_score=0.9, provenance=prov),
            )
        ],
    )
    idx.upsert_report("proj-1", rep1)
    rep1_v2 = rep1.model_copy(deep=True)
    rep1_v2.source_fingerprint = "fp2"
    idx.upsert_report("proj-1", rep1_v2)

    assert len(idx.get_report_history("proj-1", "a1")) == 2
    assert idx.get_current_report("proj-1", "a1").source_fingerprint == "fp2"
    assert idx.get_current_report("proj-2", "a1") is None  # Project isolation

    hits = idx.search(
        FootageSearchQuery(project_id="proj-1", query_text="product closeup sharp", min_quality_score=0.7),
        priorities=ShotRankingPriorities(genre="commercial"),
    )
    assert len(hits) == 1 and hits[0].asset_id == "a1"
    assert idx.search(FootageSearchQuery(project_id="proj-2", query_text="product")) == []


def test_job_cancellation_uninstalled_backends_and_sanitization(tmp_path: Path) -> None:
    engine = AnalysisJobEngine(tmp_path)
    ev = threading.Event()
    ev.set()
    job = engine.run_batch(
        project_id="p1",
        asset_items=[("a1", tmp_path / "x.mp4")],
        worker_fn=lambda _a, _p: None,
        cancel_event=ev,
    )
    assert job.status == AnalysisJobStatus.CANCELLED

    assert UninstalledObjectBackend().is_available() is False
    assert UninstalledOcrBackend().is_available() is False
    gw = MultimodalPrivacyGateway(RainSettings(workspace_root=tmp_path, allow_external_media_upload=False))
    assert GroqWhisperPlaceholderBackend(gw).is_available() is False

    txt = sanitize_text_observation(
        TextObservation(
            asset_id="a1",
            timestamp_seconds=1.0,
            text="Sale\x00Now",
            confidence=0.9,
            provenance=AnalysisProvenance(method="local_model"),
        )
    )
    assert "\x00" not in txt.text
    seg = sanitize_speech_segment(
        SpeechSegment(
            asset_id="a1",
            start_seconds=0.0,
            end_seconds=1.0,
            text="Hello\x07world",
            provenance=AnalysisProvenance(method="local_model"),
        )
    )
    assert "\x07" not in seg.text
