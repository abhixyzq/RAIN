"""Integration tests for Phase 04 real-media vision, audio, reference, and tool pipeline."""

from __future__ import annotations

from pathlib import Path

import pytest

from rain.ai.tools import build_default_tool_registry
from rain.core.config import RainSettings
from rain.media.assets import compute_full_sha256
from rain.media.ffmpeg import FfmpegRunner
from rain.vision.footage_index import FootageKnowledgeIndex, FootageSearchQuery
from rain.vision.intelligence_pipeline import analyze_media_asset
from rain.vision.reference_analyzer import analyze_reference_video
from rain.vision.scene_detector import merge_scenes, split_scene


def _make_multiscene_test_video(runner: FfmpegRunner, out_path: Path) -> None:
    """Create a 3-scene synthetic MP4: static red (1.5s) -> moving testsrc2 (1.5s) -> dark blue (1.0s) + tone+silence."""
    runner.run_ffmpeg(
        [
            "-y",
            "-f", "lavfi", "-i", "color=c=red:size=480x270:rate=30:duration=1.5",
            "-f", "lavfi", "-i", "testsrc2=size=480x270:rate=30:duration=1.5",
            "-f", "lavfi", "-i", "color=c=0x050520:size=480x270:rate=30:duration=1.0",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=2.0",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=2.0",
            "-filter_complex",
            "[0:v][1:v][2:v]concat=n=3:v=1:a=0[vout];[3:a][4:a]concat=n=2:v=0:a=1[aout]",
            "-map", "[vout]",
            "-map", "[aout]",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            str(out_path),
        ],
        output_path=out_path,
        timeout=45.0,
    )


def test_real_multiscene_vision_pipeline_and_tools(tmp_path: Path) -> None:
    runner = FfmpegRunner()
    vid = tmp_path / "multiscene_test.mp4"
    _make_multiscene_test_video(runner, vid)
    orig_sha = compute_full_sha256(vid)

    settings = RainSettings(workspace_root=tmp_path, allow_external_media_upload=False)
    index_db = tmp_path / "footage_index.db"
    index = FootageKnowledgeIndex(index_db)

    rep = analyze_media_asset(
        vid,
        asset_id="asset-ms-1",
        project_id="proj-ms",
        cache_dir=tmp_path / "cache",
        index=index,
        settings=settings,
        runner=runner,
    )

    assert rep.sampled_frame_count >= 2
    assert len(rep.scenes) >= 2
    assert rep.quality_summary is not None
    assert rep.motion_summary is not None
    assert rep.audio_summary is not None
    assert len(rep.audio_summary.silence_intervals) >= 1
    assert rep.capability_statuses["frame_extraction"] == "VERIFIED"
    assert rep.capability_statuses["scene_detection"] == "VERIFIED"
    assert rep.capability_statuses["cloud_multimodal_vision"] == "BLOCKED"
    assert rep.reported_charges_usd == 0.0

    # Cache reuse on second call
    rep_cached = analyze_media_asset(
        vid,
        asset_id="asset-ms-1",
        project_id="proj-ms",
        cache_dir=tmp_path / "cache",
        index=index,
        settings=settings,
        runner=runner,
    )
    assert rep_cached.created_at == rep.created_at

    # Scene merge & split
    if len(rep.scenes) >= 2:
        merged = merge_scenes(rep.scenes, 0, 1)
        assert len(merged) == len(rep.scenes) - 1
        split_res = split_scene(merged, 0, round((merged[0].start_seconds + merged[0].end_seconds) / 2.0, 3))
        assert len(split_res) == len(merged) + 1

    # Reference style analysis
    ref_rep = analyze_reference_video(vid, tmp_path / "ref_cache", asset_id="asset-ms-1", runner=runner)
    assert ref_rep.scene_count >= 2
    assert ref_rep.duration_seconds == pytest.approx(4.0, abs=0.3)

    # Search & Phase 04 Read-Only Tools
    hits = index.search(FootageSearchQuery(project_id="proj-ms", query_text="multiscene"))
    assert len(hits) >= 1

    tool_reg = build_default_tool_registry([tmp_path])
    t_res = tool_reg.execute("rain.vision.list_analyzed", {"index_db_path": str(index_db), "project_id": "proj-ms"})
    assert t_res.success is True and len(t_res.data["reports"]) == 1

    broll_res = tool_reg.execute("rain.vision.find_broll", {"index_db_path": str(index_db), "project_id": "proj-ms"})
    assert broll_res.success is True and len(broll_res.data["candidates"]) >= 1

    # Original media integrity verified unchanged
    assert compute_full_sha256(vid) == orig_sha
