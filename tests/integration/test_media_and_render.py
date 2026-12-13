"""Integration tests and full End-to-End Phase 02 demonstration with real FFmpeg media."""

from __future__ import annotations

import hashlib
from pathlib import Path
from unittest.mock import patch

import pytest

from rain.media.assets import AssetRegistry, compute_full_sha256
from rain.media.ffmpeg import FfmpegExecutionError, FfmpegRunner
from rain.media.hwaccel import test_hardware_acceleration as run_hwaccel_probe
from rain.media.proxy import ProxyProfile, create_proxy
from rain.media.scanner import inspect_media_file, scan_media_folder
from rain.media.thumbnails import extract_thumbnail, generate_contact_sheet
from rain.media.waveform import extract_waveform
from rain.render.ffmpeg_backend import FfmpegRenderBackend
from rain.timeline.models import Clip, Effect, MediaReference, RationalTime
from rain.timeline.operations import TimelineEditor
from rain.timeline.otio_adapter import export_otio_file
from rain.timeline.persistence import create_project, save_project


def _generate_synthetic_video(runner: FfmpegRunner, out_path: Path, color: str, duration: float = 1.5) -> None:
    runner.run_ffmpeg(
        [
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={color}:size=640x360:rate=30:duration={duration}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:sample_rate=44100:duration={duration}",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(out_path),
        ],
        output_path=out_path,
        timeout=30.0,
    )


def _generate_synthetic_audio(runner: FfmpegRunner, out_path: Path, duration: float = 2.5) -> None:
    runner.run_ffmpeg(
        [
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=523.25:sample_rate=44100:duration={duration}",
            "-c:a",
            "aac",
            str(out_path),
        ],
        output_path=out_path,
        timeout=30.0,
    )


def test_hardware_acceleration_and_software_fallback() -> None:
    report = run_hwaccel_probe()
    assert len(report.tested_encoders) >= 4
    assert any(r.encoder == "libx264" and r.passed for r in report.tested_encoders)

    # Simulate hardware encoder failure -> must fall back to software cleanly
    with patch("rain.media.hwaccel.smoke_test_encoder") as mock_smoke:
        from rain.media.hwaccel import EncoderTestResult

        def _fake(runner, encoder, codec, backend, is_hw):
            if is_hw:
                return EncoderTestResult(
                    encoder=encoder, codec=codec, backend=backend, is_hardware=True, passed=False, error="Simulated fail"
                )
            return EncoderTestResult(
                encoder=encoder, codec=codec, backend="software", is_hardware=False, passed=True, elapsed_seconds=0.1
            )

        mock_smoke.side_effect = _fake
        fallback_report = run_hwaccel_probe()
        assert fallback_report.preferred_h264.is_hardware is False
        assert fallback_report.preferred_h264.fallback_used is True
        assert fallback_report.preferred_h264.encoder == "libx264"


def test_scanner_edge_cases_and_asset_registry(tmp_path: Path) -> None:
    runner = FfmpegRunner()
    media_dir = tmp_path / "media"
    media_dir.mkdir()

    clip_ok = media_dir / "clip with spaces_üñîçødé.mp4"
    _generate_synthetic_video(runner, clip_ok, "blue", duration=1.0)
    dup_clip = media_dir / "clip_duplicate.mp4"
    dup_clip.write_bytes(clip_ok.read_bytes())

    corrupt = media_dir / "corrupted.mp4"
    corrupt.write_bytes(b"not a real mp4 file")

    empty = media_dir / "empty.mp4"
    empty.write_bytes(b"")

    results = scan_media_folder(media_dir, runner=runner)
    by_name = {r.file_name: r for r in results}
    assert by_name[clip_ok.name].status == "valid"
    assert by_name[corrupt.name].status == "corrupted"
    assert by_name[empty.name].status == "empty"

    # SQLite AssetRegistry
    reg = AssetRegistry(tmp_path / "rain_assets.db")
    assert reg.get_schema_version() == 1
    a1 = reg.register_media(by_name[clip_ok.name], compute_full_hash=True)
    a2 = reg.register_media(by_name[dup_clip.name])
    dups = reg.find_duplicates()
    assert len(dups) == 1
    assert {x.asset_id for x in next(iter(dups.values()))} == {a1.asset_id, a2.asset_id}

    # Missing media & relink
    dup_bytes = dup_clip.read_bytes()
    dup_clip.unlink()
    missing = reg.check_missing_assets()
    assert len(missing) == 1 and missing[0].asset_id == a2.asset_id
    relocated = media_dir / "relocated_clip.mp4"
    relocated.write_bytes(dup_bytes)
    relinked = reg.relink_asset(a2.asset_id, relocated)
    assert relinked.missing is False
    assert relinked.file_name == "relocated_clip.mp4"


def test_end_to_end_phase02_demonstration(tmp_path: Path) -> None:
    """Full 15-step End-to-End Phase 02 demonstration using synthetic local media."""
    runner = FfmpegRunner()
    source_dir = tmp_path / "source_media"
    source_dir.mkdir()

    # 1-2. Generate 3 synthetic video clips + 1 audio asset
    v1_path = source_dir / "clip_01_red.mp4"
    v2_path = source_dir / "clip_02_green.mp4"
    v3_path = source_dir / "clip_03_blue.mp4"
    a1_path = source_dir / "bgm_tone.m4a"
    _generate_synthetic_video(runner, v1_path, "red", duration=1.5)
    _generate_synthetic_video(runner, v2_path, "green", duration=1.5)
    _generate_synthetic_video(runner, v3_path, "blue", duration=1.5)
    _generate_synthetic_audio(runner, a1_path, duration=3.0)

    original_hashes = {p: compute_full_sha256(p) for p in (v1_path, v2_path, v3_path, a1_path)}

    # 3-4. Inspect and register media assets
    reg = AssetRegistry(tmp_path / "assets.db")
    inspections = [inspect_media_file(p, runner=runner) for p in (v1_path, v2_path, v3_path, a1_path)]
    assert all(i.status == "valid" for i in inspections)
    assets = [reg.register_media(i) for i in inspections]

    # 5. Create RAIN project
    project, project_file = create_project("Phase 02 Demo", tmp_path / "projects", width=640, height=360, fps_num=30)
    proj_dir = project_file.parent
    editor = TimelineEditor(project)
    for asset, insp in zip(assets, inspections):
        reg.link_to_project(project.id, asset.asset_id)
        editor.add_media(
            MediaReference(
                asset_id=asset.asset_id,
                file_path=asset.file_path,
                media_type=asset.media_type,
                duration_seconds=insp.duration_seconds,
            )
        )

    # 6. Generate proxies, thumbnails, contact sheet, and waveform
    proxy_res = create_proxy(v1_path, proj_dir / "proxies", profile=ProxyProfile.P360, runner=runner)
    assert Path(proxy_res.proxy_path).is_file()
    proxy_cached = create_proxy(v1_path, proj_dir / "proxies", profile=ProxyProfile.P360, runner=runner)
    assert proxy_cached.cache_hit is True
    reg.set_proxy_path(assets[0].asset_id, Path(proxy_res.proxy_path))
    reg.record_generated_asset("proxy", Path(proxy_res.proxy_path), source_asset_id=assets[0].asset_id, profile="360p")

    thumb_res = extract_thumbnail(v1_path, proj_dir / "thumbnails", runner=runner)
    assert Path(thumb_res.output_path).is_file()
    sheet_res = generate_contact_sheet(v1_path, proj_dir / "thumbnails", columns=2, rows=2, runner=runner)
    assert Path(sheet_res.output_path).is_file()
    wf = extract_waveform(a1_path, bucket_count=60, runner=runner)
    assert wf.bucket_count == 60
    assert wf.peak_dbfs <= 0.0

    # 7-9. Construct multi-clip timeline, trim, rearrange, and include audio
    tl = editor.project.get_active_timeline()
    v_track = tl.tracks[0]
    a_track = tl.tracks[1]

    c1 = Clip(
        name="Red",
        asset_id=assets[0].asset_id,
        source_path=str(v1_path),
        source_in=RationalTime(value=0, rate_num=30),
        source_out=RationalTime(value=30, rate_num=30),  # 1.0s
        timeline_start=RationalTime(value=0, rate_num=30),
        effects=[Effect(effect_type="fade_in", parameters={"duration": 0.25})],
    )
    c2 = Clip(
        name="Green",
        asset_id=assets[1].asset_id,
        source_path=str(v2_path),
        source_in=RationalTime(value=0, rate_num=30),
        source_out=RationalTime(value=30, rate_num=30),  # 1.0s
        timeline_start=RationalTime(value=30, rate_num=30),
    )
    c3 = Clip(
        name="Blue",
        asset_id=assets[2].asset_id,
        source_path=str(v3_path),
        source_in=RationalTime(value=0, rate_num=30),
        source_out=RationalTime(value=30, rate_num=30),  # 1.0s
        timeline_start=RationalTime(value=60, rate_num=30),
        effects=[Effect(effect_type="fade_out", parameters={"duration": 0.25})],
    )
    editor.add_clip(v_track.id, c1)
    editor.add_clip(v_track.id, c2)
    editor.add_clip(v_track.id, c3)

    # Rearrange order: Blue -> Red -> Green
    editor.reorder_clips(v_track.id, [c3.id, c1.id, c2.id])

    # Add audio track clip
    ca = Clip(
        name="BGM",
        asset_id=assets[3].asset_id,
        source_path=str(a1_path),
        source_in=RationalTime(value=0, rate_num=30),
        source_out=RationalTime(value=90, rate_num=30),  # 3.0s
        timeline_start=RationalTime(value=0, rate_num=30),
        volume=0.6,
    )
    editor.add_clip(a_track.id, ca)
    save_project(editor.project, project_file)

    # 10-11. Validate & export OTIO
    active_tl = editor.project.get_active_timeline()
    otio_path = proj_dir / "demo.otio"
    otio_rep = export_otio_file(active_tl, otio_path)
    assert otio_path.is_file()
    assert otio_rep.clips_converted == 4

    # 12-14. Render actual playable MP4 and verify with FFprobe
    render_out = proj_dir / "renders" / "phase02_demo.mp4"
    backend = FfmpegRenderBackend(runner=runner)
    render_res = backend.render(editor.project, render_out)
    assert Path(render_res.output_path).is_file()
    assert render_res.duration_seconds == pytest.approx(3.0, abs=0.25)
    assert render_res.width == 640
    assert render_res.height == 360
    assert render_res.audio_codec is not None

    # 15. Confirm original source media remains completely unchanged
    for p, expected_sha in original_hashes.items():
        assert compute_full_sha256(p) == expected_sha
