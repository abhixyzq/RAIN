"""Integration tests for Phase 10 Procedural Asset Generation, Provenance, Validation & Timeline Render."""

from __future__ import annotations

from pathlib import Path

from rain.generate.procedural_provider import execute_generation_request
from rain.generate.prompt_compiler import compile_generation_prompt
from rain.media.scanner import inspect_media_file
from rain.render.ffmpeg_backend import FfmpegRenderBackend
from rain.timeline.models import Clip, RationalTime
from rain.timeline.operations import TimelineEditor
from rain.timeline.persistence import create_project


def test_phase10_procedural_image_video_audio_and_timeline_render(tmp_path: Path) -> None:
    req_img = compile_generation_prompt("Warm gold studio product background", project_id="p10", modality="BACKGROUND_GENERATION", width=640, height=360)
    res_img = execute_generation_request(req_img, tmp_path / "bg_stage.png")
    assert res_img.status == "COMPLETED" and res_img.asset is not None
    assert res_img.asset.provenance.media_origin == "procedural_generated"
    assert res_img.asset.quality.valid is True and res_img.cost.cost_usd == 0.0

    req_vid = compile_generation_prompt("Dark dramatic abstract spotlight", project_id="p10", modality="TEXT_TO_VIDEO", width=640, height=360, duration_seconds=2.0)
    res_vid = execute_generation_request(req_vid, tmp_path / "bg_anim.mp4")
    assert res_vid.status == "COMPLETED" and inspect_media_file(res_vid.asset.file_path).status == "valid"

    req_aud = compile_generation_prompt("Soft ambient pad", project_id="p10", modality="AUDIO_GENERATION", duration_seconds=2.0)
    res_aud = execute_generation_request(req_aud, tmp_path / "pad.wav")
    assert res_aud.status == "COMPLETED" and Path(res_aud.asset.file_path).is_file()

    # Integrate generated procedural video + audio into canonical timeline and render
    proj, _ = create_project("Phase 10 Hybrid", tmp_path / "projects", width=640, height=360, fps_num=15)
    ed = TimelineEditor(proj)
    vt = ed.project.get_active_timeline().tracks[0]
    at = ed.project.get_active_timeline().tracks[1]
    ed.add_clip(vt.id, Clip(name="ProcBG", source_path=res_vid.asset.file_path, source_in=RationalTime(value=0, rate_num=15), source_out=RationalTime(value=30, rate_num=15), timeline_start=RationalTime(value=0, rate_num=15)))
    ed.add_clip(at.id, Clip(name="ProcPad", source_path=res_aud.asset.file_path, source_in=RationalTime(value=0, rate_num=15), source_out=RationalTime(value=30, rate_num=15), timeline_start=RationalTime(value=0, rate_num=15)))
    r = FfmpegRenderBackend().render(ed.project, tmp_path / "hybrid_out.mp4")
    assert Path(r.output_path).is_file() and r.duration_seconds > 1.5
