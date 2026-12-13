"""Integration tests for Phase 05 End-to-End Prompt-to-Timeline Execution & Revision."""

from __future__ import annotations

from pathlib import Path

import pytest

from rain.core.config import RainSettings
from rain.director.creative_critic import assess_creative_plan
from rain.director.creative_strategy import generate_and_rank_strategies
from rain.director.execution_engine import execute_editing_plan
from rain.director.intent_engine import extract_creative_brief_deterministic
from rain.director.pacing_continuity import analyze_pacing_and_duration
from rain.director.plan_compiler import compile_storyboard_to_editing_plan, evaluate_plan_capabilities
from rain.director.revision_engine import apply_prompt_revision
from rain.director.storyboard import build_storyboard, export_storyboard_html, export_storyboard_markdown
from rain.director.storytelling import compose_story_shots
from rain.media.assets import AssetRegistry, compute_full_sha256
from rain.media.ffmpeg import FfmpegRunner
from rain.media.scanner import inspect_media_file
from rain.render.ffmpeg_backend import FfmpegRenderBackend
from rain.timeline.models import MediaReference
from rain.timeline.operations import TimelineEditor
from rain.timeline.persistence import create_project, save_project
from rain.vision.footage_index import FootageKnowledgeIndex
from rain.vision.intelligence_pipeline import analyze_media_asset


def _make_clip(runner: FfmpegRunner, path: Path, color: str, dur: float = 4.0) -> None:
    runner.run_ffmpeg(
        [
            "-y",
            "-f", "lavfi", "-i", f"color=c={color}:size=640x360:rate=30:duration={dur}",
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={dur}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(path),
        ],
        output_path=path,
        timeout=30.0,
    )


def test_director_end_to_end_execution_revision_and_complex_request(tmp_path: Path) -> None:
    runner = FfmpegRunner()
    src_dir = tmp_path / "source"
    src_dir.mkdir()

    # 1. Create 4 synthetic 4s video clips (16s total) + 1 audio asset
    clips = [src_dir / f"shot_{i}.mp4" for i in range(1, 5)]
    for path, col in zip(clips, ("red", "green", "blue", "yellow")):
        _make_clip(runner, path, col, dur=4.0)

    aud_path = src_dir / "bgm.m4a"
    runner.run_ffmpeg(
        ["-y", "-f", "lavfi", "-i", "sine=frequency=523.25:sample_rate=44100:duration=16.0", "-c:a", "aac", str(aud_path)],
        output_path=aud_path,
        timeout=30.0,
    )
    orig_hashes = {p: compute_full_sha256(p) for p in [*clips, aud_path]}

    # 2. Register & analyze footage
    settings = RainSettings(workspace_root=tmp_path, allow_external_media_upload=False)
    reg = AssetRegistry(tmp_path / "assets.db")
    index = FootageKnowledgeIndex(tmp_path / "footage_index.db")
    project, proj_file = create_project("Director E2E", tmp_path / "projects", width=640, height=360, fps_num=30)
    proj_dir = proj_file.parent

    for p in [*clips, aud_path]:
        insp = inspect_media_file(p, runner=runner)
        asset = reg.register_media(insp)
        reg.link_to_project(project.id, asset.asset_id)
        project.media_references.append(
            MediaReference(
                asset_id=asset.asset_id,
                file_path=asset.file_path,
                media_type=asset.media_type,
                duration_seconds=insp.duration_seconds,
            )
        )
        analyze_media_asset(
            p,
            asset_id=asset.asset_id,
            project_id=project.id,
            cache_dir=proj_dir / "vision_cache",
            index=index,
            settings=settings,
            runner=runner,
        )
    save_project(project, proj_file)

    # 3. Demo 1: Executable 16s prompt-to-timeline execution
    prompt1 = (
        "Create a premium 16-second cinematic product-style advertisement using only the available footage. "
        "Start with a strong visual hook, use dynamic pacing, and end with a satisfying closing shot."
    )
    brief1 = extract_creative_brief_deterministic(prompt1)
    strats1 = generate_and_rank_strategies(brief1, project)
    assert strats1[0].feasibility_score > 0.5

    shots1, disclosures1 = compose_story_shots(brief1, project, index)
    sb1 = build_storyboard(brief1, project, shots1, index, disclosures=disclosures1)
    export_storyboard_markdown(sb1, proj_dir / "storyboard.md")
    export_storyboard_html(sb1, proj_dir / "storyboard.html")

    plan1 = compile_storyboard_to_editing_plan(sb1, brief1, project)
    critic1 = assess_creative_plan(brief=brief1, storyboard=sb1, editing_plan=plan1, project=project, index=index)
    assert critic1.approved is True

    editor = TimelineEditor(project)
    out_mp4_1 = proj_dir / "renders" / "v1_ad.mp4"
    out_otio_1 = proj_dir / "v1_ad.otio"
    exec_rep = execute_editing_plan(
        plan1,
        editor,
        project_file=proj_file,
        render_output_path=out_mp4_1,
        otio_output_path=out_otio_1,
        runner=runner,
    )
    assert exec_rep.timeline_valid is True
    assert out_mp4_1.is_file()
    assert out_otio_1.is_file()
    v1_insp = inspect_media_file(out_mp4_1, runner=runner)
    assert v1_insp.status == "valid" and v1_insp.duration_seconds == pytest.approx(16.0, abs=0.5)

    # 4. Targeted Prompt Revision & Re-render
    rev_res = apply_prompt_revision(editor, "Make the introduction faster")
    assert rev_res.new_duration_seconds < rev_res.old_duration_seconds
    out_mp4_2 = proj_dir / "renders" / "v2_revised.mp4"
    render2 = FfmpegRenderBackend(runner=runner).render(editor.project, out_mp4_2)
    assert Path(render2.output_path).is_file()
    assert render2.duration_seconds < v1_insp.duration_seconds

    # 5. Demo 2: Complex Request with Unsupported Requirements (Section 31)
    prompt2 = (
        "Create a 30-second premium advertisement with Hindi narration, animated typography, "
        "cinematic color grading, sophisticated transitions, and professional sound design."
    )
    brief2 = extract_creative_brief_deterministic(prompt2)
    assert len(brief2.unsupported_requirements) >= 4
    sb2 = build_storyboard(brief2, project, shots1, index, disclosures=disclosures1)
    pacing2 = analyze_pacing_and_duration(brief2, sb2, project)
    assert pacing2.duration_feasible is False

    plan2 = compile_storyboard_to_editing_plan(sb2, brief2, project)
    cap2 = evaluate_plan_capabilities(plan2, project)
    assert cap2.fully_executable is False
    assert len(cap2.pending_advanced_operations) >= 4

    # Must block full execution without partial preview authorization
    with pytest.raises(PermissionError, match="allow_partial_preview=True"):
        execute_editing_plan(plan2, TimelineEditor(project), allow_partial_preview=False)

    # 6. Original media hashes 100% unchanged
    for p, h in orig_hashes.items():
        assert compute_full_sha256(p) == h
