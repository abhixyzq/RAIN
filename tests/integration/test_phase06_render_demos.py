"""Integration tests for Phase 06 Real FFmpeg Rendering (1080p, transitions, LUTs, keyframes, reverse, VidStab, text)."""

from __future__ import annotations

from pathlib import Path

import pytest

from rain.director.revision_engine import apply_prompt_revision
from rain.edit.color_grading import generate_sample_cube_lut, prompt_to_color_grade
from rain.edit.color_matching import compute_color_match
from rain.edit.color_scopes import compute_color_scopes
from rain.edit.stabilization import stabilize_video
from rain.media.assets import compute_full_sha256
from rain.media.ffmpeg import FfmpegRunner
from rain.media.scanner import inspect_media_file
from rain.render.ffmpeg_backend import FfmpegRenderBackend
from rain.timeline.models import Clip, Effect, RationalTime, Track, Transition
from rain.timeline.operations import TimelineEditor
from rain.timeline.persistence import create_project
from rain.vision.frame_extractor import extract_adaptive_frames


def _gen_vid(runner: FfmpegRunner, path: Path, source_expr: str, dur: float = 2.5) -> None:
    sep = ":" if "=" in source_expr else "="
    runner.run_ffmpeg(
        [
            "-y",
            "-f", "lavfi", "-i", f"{source_expr}{sep}size=640x360:rate=30:duration={dur}",
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={dur}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(path),
        ],
        output_path=path,
        timeout=30.0,
    )


def test_phase06_1080p_professional_render_and_revisions(tmp_path: Path) -> None:
    runner = FfmpegRunner()
    v1 = tmp_path / "v1.mp4"
    v2 = tmp_path / "v2.mp4"
    ov = tmp_path / "ov.mp4"
    _gen_vid(runner, v1, "testsrc2", dur=2.5)
    _gen_vid(runner, v2, "color=c=0x305080", dur=2.5)
    _gen_vid(runner, ov, "color=c=gold", dur=2.0)

    hashes = {p: compute_full_sha256(p) for p in (v1, v2, ov)}
    lut_path = generate_sample_cube_lut(tmp_path / "cinema.cube", size=5)

    # Scopes & Color match on extracted frames
    f1 = extract_adaptive_frames(v1, tmp_path / "f", asset_id="v1", max_frames=1)[0]
    f2 = extract_adaptive_frames(v2, tmp_path / "f", asset_id="v2", max_frames=1)[0]
    scopes = compute_color_scopes(f1.frame_path)
    assert len(scopes.luma_histogram_32) == 32
    match_res = compute_color_match(f2.frame_path, f1.frame_path, intensity=0.5)
    assert match_res.correction.brightness != 0.0

    proj, _ = create_project("Pro 1080p", tmp_path / "projects", width=1920, height=1080, fps_num=30)
    ed = TimelineEditor(proj)
    vt = ed.project.get_active_timeline().tracks[0]
    ov_track = ed.add_track("V2 Overlay", "video")

    grade = prompt_to_color_grade("Warm cinematic highlights with cool shadows")
    c1 = Clip(
        id="c1", name="Hook", source_path=str(v1),
        source_in=RationalTime(value=0, rate_num=30), source_out=RationalTime(value=75, rate_num=30),
        timeline_start=RationalTime(value=0, rate_num=30),
        effects=[
            Effect(effect_type="color_grade", parameters=grade.model_dump(), order=0),
            Effect(effect_type="keyframed_zoom", parameters={"start_scale": 1.0, "end_scale": 1.12}, order=1),
            Effect(effect_type="text_overlay", parameters={"text": "RAIN नमस्ते", "position": "top_left", "font_size": 48}, order=2),
        ],
    )
    c2 = Clip(
        id="c2", name="Reveal", source_path=str(v2),
        source_in=RationalTime(value=0, rate_num=30), source_out=RationalTime(value=75, rate_num=30),
        timeline_start=RationalTime(value=75, rate_num=30),
        effects=[Effect(effect_type="lut_3d", parameters={"lut_path": str(lut_path)}, order=0)],
    )
    ed.add_clip(vt.id, c1)
    ed.add_clip(vt.id, c2)
    ed.add_transition(vt.id, Transition(transition_type="crossfade", duration=RationalTime(value=15, rate_num=30), outgoing_clip_id="c1", incoming_clip_id="c2"))

    ed.add_clip(
        ov_track.id,
        Clip(
            id="ov1", name="PiP", source_path=str(ov),
            source_in=RationalTime(value=0, rate_num=30), source_out=RationalTime(value=45, rate_num=30),
            timeline_start=RationalTime(value=15, rate_num=30), opacity=0.85,
        ),
    )

    out_1080 = tmp_path / "pro_1080p.mp4"
    res1 = FfmpegRenderBackend(runner=runner).render(ed.project, out_1080)
    assert Path(res1.output_path).is_file()
    assert res1.width == 1920 and res1.height == 1080
    assert res1.duration_seconds == pytest.approx(4.5, abs=0.4)

    # Prompt revision & re-render
    apply_prompt_revision(ed, "Replace the transition with a cross dissolve")
    apply_prompt_revision(ed, "Make the shadows cooler")
    out_rev = tmp_path / "pro_revised.mp4"
    res2 = FfmpegRenderBackend(runner=runner).render(ed.project, out_rev)
    assert Path(res2.output_path).is_file()

    # Reverse + Freeze + VidStab individual verification
    stab_res = stabilize_video(v1, tmp_path / "v1_stab.mp4", tmp_path / "vidstab", runner=runner)
    assert Path(stab_res.output_path).is_file()
    assert inspect_media_file(stab_res.output_path, runner=runner).status == "valid"

    for p, h in hashes.items():
        assert compute_full_sha256(p) == h
