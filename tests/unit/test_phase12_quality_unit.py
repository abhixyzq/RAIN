"""Unit tests for Phase 12 Quality Control (Defect Detection, Regression Guard, Comparator, History)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import cv2
import numpy as np

from rain.ai.gateway import RainCloudGateway
from rain.ai.providers.base import CostClassification, InferenceResponse, UsageMetrics
from rain.core.config import RainSettings
from rain.media.ffmpeg import FfmpegRunner
from rain.quality.refinement_engine import run_ai_metadata_review
from rain.quality.inspector import RainInspector
from rain.quality.quality_cache import QualityHistoryStore
from rain.quality.regression_guard import check_quality_regression, compare_candidates
from rain.quality.schemas import (
    FinalQualityReport,
    QualityInspectionRequest,
    QualityInspectionResult,
    QualityScorecard,
    UserFeedback,
)
from rain.quality.video_quality import compute_full_reference_ssim_psnr


def test_defect_detection_black_frozen_resolution_duration_safe_area_and_ssim(tmp_path: Path) -> None:
    # Create video with 10 black frames + 10 identical frozen frames (640x360)
    vp = tmp_path / "defective.mp4"
    w = cv2.VideoWriter(str(vp), cv2.VideoWriter_fourcc(*"mp4v"), 15.0, (640, 360))
    for _ in range(10):
        w.write(np.zeros((360, 640, 3), dtype=np.uint8))
    static = np.full((360, 640, 3), (80, 140, 200), dtype=np.uint8)
    cv2.putText(static, "STATIC", (100, 180), cv2.FONT_HERSHEY_SIMPLEX, 2.0, (255, 255, 255), 3)
    for _ in range(10):
        w.write(static)
    w.release()

    insp = RainInspector().inspect_output(
        QualityInspectionRequest(
            project_id="p1",
            output_path=str(vp),
            expected_width=1280,
            expected_height=720,
            expected_duration_sec=10.0,
            require_audio=True,
            safe_area_boxes=[(0.0, 0.0, 0.2, 0.1)],
        )
    )
    assert insp.passed_mandatory_gates is False
    cats = {d.category for d in insp.defects}
    assert "VIDEO_TEMPORAL" in cats
    assert "USER_REQUIREMENT" in cats
    assert "AUDIO" in cats
    assert "TYPOGRAPHY" in cats

    # Full-reference SSIM/PSNR against self
    fr = compute_full_reference_ssim_psnr(vp, vp, runner=FfmpegRunner())
    assert fr["ssim"] == 1.0 and fr["psnr"] == 100.0


def test_regression_guard_comparator_ai_review_and_history_store(tmp_path: Path) -> None:
    sc_good = QualityScorecard(technical_compliance=100, visual_consistency=100, audio_compliance=100, requirement_satisfaction=100, overall_score=100, mandatory_passed=True)
    sc_bad = QualityScorecard(technical_compliance=100, visual_consistency=80, audio_compliance=50, requirement_satisfaction=50, overall_score=70, mandatory_passed=False)
    r_good = QualityInspectionResult(project_id="p1", output_path="a.mp4", scorecard=sc_good, passed_mandatory_gates=True)
    r_bad = QualityInspectionResult(project_id="p1", output_path="b.mp4", scorecard=sc_bad, passed_mandatory_gates=False)

    assert check_quality_regression(r_good, r_bad).regressed is True
    assert compare_candidates(r_bad, r_good).winner_path == "a.mp4"

    # Mocked AI metadata review
    gw = RainCloudGateway(settings=RainSettings(workspace_root=tmp_path, allow_cloud_inference=True, ai_mode="FREE_ONLY"))
    mock_prov = MagicMock()
    mock_prov.has_api_key = True
    mock_prov.last_rate_limit = None
    mock_prov.generate.return_value = InferenceResponse(
        model_id="m1",
        provider_id="groq",
        content='{"creative_summary": "Audio too quiet", "suggested_action": "normalize_audio_loudness", "rationale": "Match -14 LUFS"}',
        usage=UsageMetrics(prompt_tokens=40, completion_tokens=30),
        cost_classification=CostClassification.FREE_TIER_VERIFIED,
    )
    gw.providers = {"groq": mock_prov}
    rev, meta = run_ai_metadata_review(r_bad, gateway=gw, candidates=[("groq", "m1")])
    assert rev.suggested_action == "normalize_audio_loudness" and meta["cost_usd"] == 0.0

    # History & feedback isolation
    store = QualityHistoryStore(tmp_path / "qhist.db")
    store.save_report(FinalQualityReport(project_id="p1", initial_inspection=r_bad, final_inspection=r_good, verified=True))
    assert len(store.list_reports("p1")) == 1 and len(store.list_reports("p2")) == 0
    store.save_feedback(UserFeedback(project_id="p1", approved=True, notes="Looks crisp"))
    assert len(store.list_feedback("p1")) == 1
