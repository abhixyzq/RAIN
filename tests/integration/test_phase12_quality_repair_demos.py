"""Integration tests for Phase 12 Automatic Defect Repair & Regression Guard Rollback."""

from __future__ import annotations

from pathlib import Path

from rain.media.assets import compute_full_sha256
from rain.media.ffmpeg import FfmpegRunner
from rain.quality.refinement_engine import run_bounded_refinement
from rain.quality.schemas import QualityInspectionRequest
from rain.render.ffmpeg_backend import FfmpegRenderBackend
from rain.timeline.models import Clip, Effect, RationalTime
from rain.timeline.operations import TimelineEditor
from rain.timeline.persistence import create_project


def test_phase12_automatic_repair_fixes_resolution_and_audio_loudness(tmp_path: Path) -> None:
    runner = FfmpegRunner()
    src = tmp_path / "src.mp4"
    runner.run_ffmpeg(
        [
            "-y",
            "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=15:duration=3.0",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3.0",
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac",
            str(src),
        ],
        output_path=src,
        timeout=30.0,
    )
    sha_before = compute_full_sha256(src)

    # Build deliberately defective project: 640x360 instead of 1280x720, and very quiet audio (volume=0.05)
    proj, _ = create_project("DefectRepair", tmp_path / "projects", width=640, height=360, fps_num=15)
    ed = TimelineEditor(proj)
    vt = ed.project.get_active_timeline().tracks[0]
    ed.add_clip(
        vt.id,
        Clip(
            name="QuietLowRes",
            source_path=str(src),
            source_in=RationalTime(value=0, rate_num=15),
            source_out=RationalTime(value=45, rate_num=15),
            timeline_start=RationalTime(value=0, rate_num=15),
            volume=0.05,
            effects=[Effect(effect_type="text_overlay", parameters={"text": "RAIN", "position": "top_left"})],
        ),
    )
    init_mp4 = tmp_path / "initial_bad.mp4"
    FfmpegRenderBackend(runner=runner).render(ed.project, init_mp4)

    report = run_bounded_refinement(
        ed.project,
        QualityInspectionRequest(
            project_id=ed.project.id,
            output_path=str(init_mp4),
            expected_width=1280,
            expected_height=720,
            expected_duration_sec=3.0,
            require_audio=True,
        ),
        tmp_path / "repairs",
        max_iterations=2,
        runner=runner,
    )
    assert report.initial_inspection.passed_mandatory_gates is False
    assert report.final_inspection.passed_mandatory_gates is True
    assert report.final_inspection.scorecard.overall_score > report.initial_inspection.scorecard.overall_score
    assert len(report.iterations) >= 1 and report.iterations[0].accepted is True
    assert compute_full_sha256(src) == sha_before
