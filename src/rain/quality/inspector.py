"""RAIN Central Quality Inspector, Requirement Validator & Explainable Scorecard."""

from __future__ import annotations

import time
from pathlib import Path

from rain.core.security import validate_local_path
from rain.media.ffmpeg import FfmpegRunner
from rain.media.scanner import inspect_media_file
from rain.quality.audio_quality import inspect_audio_quality
from rain.quality.quality_profiles import get_quality_profile
from rain.quality.schemas import (
    QualityDefect,
    QualityEvidence,
    QualityInspectionRequest,
    QualityInspectionResult,
    QualityMetric,
    QualityScorecard,
    RequirementAssessment,
)
from rain.quality.video_quality import analyze_video_frames_streaming


class RainInspector:
    """Runs technical, video, audio, typography safe-area, and user-requirement inspections."""

    def __init__(self, *, runner: FfmpegRunner | None = None) -> None:
        self.runner = runner or FfmpegRunner()

    def inspect_output(self, request: QualityInspectionRequest) -> QualityInspectionResult:
        t0 = time.perf_counter()
        vp = validate_local_path(request.output_path, must_exist=True)
        profile = get_quality_profile(request.profile_id)
        info = inspect_media_file(vp, runner=self.runner)

        metrics: list[QualityMetric] = []
        defects: list[QualityDefect] = []
        reqs: list[RequirementAssessment] = []

        # 1. Technical stream & resolution checks
        if info.status != "valid" or not info.video_codec:
            defects.append(
                QualityDefect(
                    category="VIDEO_TECHNICAL",
                    severity="CRITICAL",
                    summary=f"Invalid output video stream: {info.error or 'missing video codec'}",
                    evidence=QualityEvidence(source="MEASURED", asset_or_ref=str(vp)),
                )
            )
        else:
            metrics.append(QualityMetric(name="width", value=float(info.width or 0), unit="px"))
            metrics.append(QualityMetric(name="height", value=float(info.height or 0), unit="px"))
            metrics.append(QualityMetric(name="duration_sec", value=float(info.duration_seconds or 0.0), unit="s"))

        if request.expected_width and request.expected_height:
            res_ok = (info.width == request.expected_width and info.height == request.expected_height)
            reqs.append(
                RequirementAssessment(
                    requirement_id="req_resolution",
                    description=f"Output resolution {request.expected_width}x{request.expected_height}",
                    priority="MANDATORY",
                    status="SATISFIED" if res_ok else "FAILED",
                    evidence=QualityEvidence(
                        source="MEASURED",
                        asset_or_ref=str(vp),
                        measured_value=f"{info.width}x{info.height}",
                        expected_value=f"{request.expected_width}x{request.expected_height}",
                    ),
                )
            )
            if not res_ok:
                defects.append(
                    QualityDefect(
                        category="USER_REQUIREMENT",
                        severity="HIGH",
                        summary=f"Resolution mismatch: got {info.width}x{info.height}, expected {request.expected_width}x{request.expected_height}.",
                        evidence=QualityEvidence(source="MEASURED", asset_or_ref=str(vp), measured_value=f"{info.width}x{info.height}", expected_value=f"{request.expected_width}x{request.expected_height}"),
                        auto_repairable=True,
                        suggested_operations=["fix_export_resolution"],
                    )
                )

        if request.expected_duration_sec is not None:
            actual_d = float(info.duration_seconds or 0.0)
            dur_ok = abs(actual_d - request.expected_duration_sec) <= profile.duration_tolerance_sec
            reqs.append(
                RequirementAssessment(
                    requirement_id="req_duration",
                    description=f"Target duration {request.expected_duration_sec}s ± {profile.duration_tolerance_sec}s",
                    priority="MANDATORY",
                    status="SATISFIED" if dur_ok else "FAILED",
                    evidence=QualityEvidence(
                        source="MEASURED",
                        asset_or_ref=str(vp),
                        measured_value=round(actual_d, 2),
                        expected_value=request.expected_duration_sec,
                    ),
                )
            )
            if not dur_ok:
                defects.append(
                    QualityDefect(
                        category="USER_REQUIREMENT",
                        severity="HIGH",
                        summary=f"Duration mismatch: got {actual_d:.2f}s, expected {request.expected_duration_sec:.2f}s.",
                        evidence=QualityEvidence(source="MEASURED", asset_or_ref=str(vp), measured_value=round(actual_d, 2), expected_value=request.expected_duration_sec),
                    )
                )

        # 2. Streaming frame quality
        v_metrics, v_defects = analyze_video_frames_streaming(vp, profile)
        metrics.extend(v_metrics)
        defects.extend(v_defects)

        # 3. Audio quality & A/V presence
        audio_score = 100.0
        if request.require_audio:
            has_aud = bool(info.audio_codec)
            reqs.append(
                RequirementAssessment(
                    requirement_id="req_audio",
                    description="Audio stream present",
                    priority="MANDATORY",
                    status="SATISFIED" if has_aud else "FAILED",
                    evidence=QualityEvidence(source="MEASURED", asset_or_ref=str(vp), measured_value=info.audio_codec),
                )
            )
            if not has_aud:
                audio_score = 0.0
                defects.append(
                    QualityDefect(
                        category="AUDIO",
                        severity="CRITICAL",
                        summary="Missing required audio stream in rendered output.",
                        evidence=QualityEvidence(source="MEASURED", asset_or_ref=str(vp)),
                    )
                )
            else:
                a_metrics, a_defects = inspect_audio_quality(vp, profile, runner=self.runner)
                metrics.extend(a_metrics)
                defects.extend(a_defects)
                audio_score = max(0.0, 100.0 - 25.0 * len(a_defects))

        # 4. Typography safe-area box checks (normalized [x, y, w, h])
        for idx, (bx, by, bw, bh) in enumerate(request.safe_area_boxes):
            m = profile.safe_margin_ratio
            if bx < m or by < m or (bx + bw) > (1.0 - m) or (by + bh) > (1.0 - m):
                defects.append(
                    QualityDefect(
                        category="TYPOGRAPHY",
                        severity="MEDIUM",
                        summary=f"Text/graphic box #{idx} extends outside {int(m*100)}% safe area.",
                        evidence=QualityEvidence(
                            source="MEASURED",
                            asset_or_ref=f"text_box_{idx}",
                            measured_value=[bx, by, bw, bh],
                            expected_value=f"within [{m}, {1.0-m}]",
                        ),
                        auto_repairable=True,
                        suggested_operations=["clamp_text_to_safe_area"],
                    )
                )

        # 5. Explainable Scorecard
        mandatory_ok = all(r.status == "SATISFIED" for r in reqs if r.priority == "MANDATORY") and not any(
            d.severity == "CRITICAL" for d in defects
        )
        tech_score = 100.0 if info.status == "valid" else 0.0
        vis_score = max(0.0, 100.0 - 20.0 * len(v_defects))
        req_score = 100.0 * (sum(1 for r in reqs if r.status == "SATISFIED") / float(max(1, len(reqs)))) if reqs else 100.0
        overall = round(0.25 * tech_score + 0.25 * vis_score + 0.25 * audio_score + 0.25 * req_score, 2)

        scorecard = QualityScorecard(
            technical_compliance=tech_score,
            visual_consistency=vis_score,
            audio_compliance=audio_score,
            requirement_satisfaction=round(req_score, 2),
            overall_score=overall,
            mandatory_passed=mandatory_ok,
        )
        return QualityInspectionResult(
            project_id=request.project_id,
            output_path=str(vp),
            metrics=metrics,
            defects=defects,
            requirements=reqs,
            scorecard=scorecard,
            passed_mandatory_gates=mandatory_ok,
            latency_seconds=round(time.perf_counter() - t0, 3),
        )
