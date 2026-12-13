"""Unit tests for RAIN Creative Director (Phase 05)."""

from __future__ import annotations

from pathlib import Path

import pytest

from rain.ai.skills import SkillRegistry
from rain.ai.structured import CreativeIntent, EditingInstruction, EditingPlan
from rain.ai.tools import build_default_tool_registry
from rain.director.aesthetic_engine import derive_aesthetic_direction
from rain.director.brand_engine import BrandStore, derive_reference_guidance
from rain.director.creative_critic import assess_creative_plan
from rain.director.creative_skills import register_creative_skills
from rain.director.creative_strategy import generate_and_rank_strategies
from rain.director.intent_engine import extract_creative_brief_deterministic
from rain.director.pacing_continuity import analyze_pacing_and_duration, evaluate_continuity
from rain.director.plan_compiler import compile_plan_to_timeline, evaluate_plan_capabilities
from rain.director.revision_engine import apply_prompt_revision
from rain.director.schemas import CompiledOperationStatus, Storyboard, StoryboardScene
from rain.director.script_engine import generate_script_from_storyboard
from rain.director.storyboard import export_storyboard_html, export_storyboard_markdown
from rain.timeline.models import Clip, MediaReference, RationalTime
from rain.timeline.operations import TimelineEditor, TimelineValidationError
from rain.timeline.persistence import create_project
from rain.vision.footage_index import FootageKnowledgeIndex
from rain.vision.schemas import ReferenceStyleReport
from rain.vision.text_analyzer import BrandProfile


def test_multilingual_brief_aesthetic_and_brand_store(tmp_path: Path) -> None:
    brief = extract_creative_brief_deterministic(
        "Create a 20-second energetic product advertisement with Hindi narration aur fast cuts chahiye."
    )
    assert "hi" in brief.detected_languages
    assert brief.target_duration_seconds == 20.0
    assert brief.genre == "product_advertisement"
    assert "Hindi/multilingual TTS narration" in brief.unsupported_requirements

    aesthetic = derive_aesthetic_direction(brief)
    assert "aspect_ratio_preserving_scale" in aesthetic.executable_operations
    assert any("TTS" in f for f in aesthetic.recommended_future_effects)

    store = BrandStore(tmp_path / "brands")
    store.save_brand("proj-1", BrandProfile(brand_name="RainCam", brand_colors=["#111111"]))
    loaded = store.load_brand("proj-1")
    assert loaded is not None and loaded.brand_name == "RainCam"


def test_strategy_script_storyboard_pacing_and_skills(tmp_path: Path) -> None:
    proj, _ = create_project("Strat Proj", tmp_path / "projects")
    proj.media_references.append(MediaReference(asset_id="a1", file_path="v1.mp4", media_type="video", duration_seconds=5.0))

    brief = extract_creative_brief_deterministic("Create a 30-second cinematic product ad.")
    ref = ReferenceStyleReport(
        asset_id="ref1",
        source_path="ref.mp4",
        duration_seconds=10.0,
        aspect_ratio="16:9",
        scene_count=5,
        avg_shot_duration_seconds=2.0,
        min_shot_duration_seconds=1.5,
        max_shot_duration_seconds=3.0,
        cuts_per_minute=24.0,
        pacing_profile="dynamic",
        mean_brightness=120.0,
        mean_saturation=80.0,
        dominant_camera_motion="low",
    )
    guidance = derive_reference_guidance(ref)
    strategies = generate_and_rank_strategies(brief, proj, reference_guidance=guidance)
    assert len(strategies) == 2
    assert strategies[0].feasibility_score >= strategies[1].feasibility_score

    sb = Storyboard(
        project_id=proj.id,
        title="Test SB",
        total_duration_seconds=5.0,
        scenes=[
            StoryboardScene(
                scene_id="SB-01",
                narrative_objective="Opening Hook",
                source_asset_id="a1",
                source_start_seconds=0.0,
                source_end_seconds=5.0,
                timeline_start_seconds=0.0,
                timeline_end_seconds=5.0,
                shot_description="Hook",
                visual_direction="Cinematic",
            )
        ],
    )
    md_path = export_storyboard_markdown(sb, tmp_path / "sb.md")
    html_path = export_storyboard_html(sb, tmp_path / "sb.html")
    assert md_path.is_file() and "SB-01" in md_path.read_text(encoding="utf-8")
    assert html_path.is_file() and "SB-01" in html_path.read_text(encoding="utf-8")

    script = generate_script_from_storyboard(brief, sb)
    assert len(script.scenes) == 1
    assert "TTS" in script.timing_disclaimer

    pacing = analyze_pacing_and_duration(brief, sb, proj)
    assert pacing.duration_feasible is False
    assert len(pacing.alternatives_if_shortfall) >= 3

    cont = evaluate_continuity(sb, proj, FootageKnowledgeIndex(tmp_path / "idx.db"), intentionally_discontinuous=True)
    assert cont.intentionally_discontinuous is True

    reg = register_creative_skills(SkillRegistry())
    tool_reg = build_default_tool_registry([tmp_path])
    vals = reg.validate_all(tool_reg)
    assert len(vals) >= 16 and all(v.valid for v in vals)


def test_capability_compiler_partial_preview_and_critic(tmp_path: Path) -> None:
    proj, _ = create_project("Compile Proj", tmp_path / "projects")
    proj.media_references.append(MediaReference(asset_id="a1", file_path="v1.mp4", media_type="video", duration_seconds=5.0))

    plan = EditingPlan(
        plan_id="p1",
        intent=CreativeIntent(goal="Ad"),
        instructions=[
            EditingInstruction(step_index=1, operation="add_clip", target_id="a1", parameters={"source_in": 0.0, "source_out": 3.0}),
            EditingInstruction(step_index=2, operation="unsupported_future_step", notes="Hindi TTS"),
            EditingInstruction(step_index=3, operation="add_clip", target_id="missing_id"),
        ],
    )
    cap = evaluate_plan_capabilities(plan, proj)
    assert cap.fully_executable is False
    assert cap.all_steps[0].status == CompiledOperationStatus.EXECUTABLE
    assert cap.all_steps[1].status == CompiledOperationStatus.UNSUPPORTED
    assert cap.all_steps[2].status == CompiledOperationStatus.MISSING_ASSET

    # Critic must NOT approve plan with missing assets
    sb = Storyboard(project_id=proj.id, title="SB", total_duration_seconds=3.0)
    critic = assess_creative_plan(
        brief=extract_creative_brief_deterministic("Ad"),
        storyboard=sb,
        editing_plan=plan,
        project=proj,
        index=FootageKnowledgeIndex(tmp_path / "idx.db"),
    )
    assert critic.approved is False

    # Partial preview gating when unsupported ops exist (without missing assets)
    partial_plan = EditingPlan(
        plan_id="p2",
        intent=CreativeIntent(goal="Ad"),
        instructions=[
            EditingInstruction(step_index=1, operation="add_clip", target_id="a1", parameters={"source_in": 0.0, "source_out": 3.0}),
            EditingInstruction(step_index=2, operation="unsupported_future_step", notes="Hindi TTS"),
        ],
    )
    editor = TimelineEditor(proj)
    with pytest.raises(PermissionError, match="allow_partial_preview=True"):
        compile_plan_to_timeline(partial_plan, editor, allow_partial_preview=False)

    _, count = compile_plan_to_timeline(partial_plan, editor, allow_partial_preview=True)
    assert count == 1


def test_targeted_revisions_and_locked_track_protection(tmp_path: Path) -> None:
    proj, _ = create_project("Rev Proj", tmp_path / "projects")
    editor = TimelineEditor(proj)
    v_track = editor.project.get_active_timeline().tracks[0]
    editor.add_clip(
        v_track.id,
        Clip(name="C1", source_path="v1.mp4", source_in=RationalTime(value=0, rate_num=30), source_out=RationalTime(value=90, rate_num=30), timeline_start=RationalTime(value=0, rate_num=30)),
    )
    editor.add_clip(
        v_track.id,
        Clip(name="C2", source_path="v2.mp4", source_in=RationalTime(value=0, rate_num=30), source_out=RationalTime(value=90, rate_num=30), timeline_start=RationalTime(value=90, rate_num=30)),
    )

    res1 = apply_prompt_revision(editor, "Make the introduction faster")
    assert res1.new_duration_seconds < res1.old_duration_seconds

    res2 = apply_prompt_revision(editor, "Remove the second clip")
    assert len(editor.project.get_active_timeline().tracks[0].clips) == 1

    # Undo restores removed clip
    editor.undo()
    assert len(editor.project.get_active_timeline().tracks[0].clips) == 2

    # Locked track prevents revision
    editor.project.get_active_timeline().tracks[0].locked = True
    with pytest.raises(TimelineValidationError, match="locked"):
        apply_prompt_revision(editor, "Remove the second clip")
