"""Unit tests for Phase 06 Effects, Keyframes, Advanced Timeline Ops, Color, Text, and NLE Bridges."""

from __future__ import annotations

from pathlib import Path

import pytest

from rain.bridge.mlt_kdenlive import export_mlt_kdenlive_xml
from rain.bridge.resolve_interchange import export_for_davinci_resolve
from rain.core.security import SecurityViolationError
from rain.director.revision_engine import apply_prompt_revision
from rain.edit.color_correction import ColorCorrectionParams, build_color_correction_filters
from rain.edit.color_grading import generate_sample_cube_lut, prompt_to_color_grade, validate_cube_lut
from rain.edit.color_management import get_color_management_status
from rain.edit.compositing import build_blend_filter
from rain.edit.effects import build_default_effect_registry
from rain.edit.keyframes import (
    add_keyframe,
    copy_keyframes,
    evaluate_keyframes,
    remove_keyframe,
    reverse_keyframes,
    to_ffmpeg_piecewise_expr,
    update_keyframe,
)
from rain.edit.text_overlay import TextOverlayParams, build_drawtext_filter
from rain.edit.time_remap import build_atempo_chain
from rain.edit.transitions import resolve_xfade_name, validate_transition_handles
from rain.timeline.models import Clip, Effect, RationalTime, Transition
from rain.timeline.operations import TimelineEditor
from rain.timeline.persistence import create_project


def test_effect_registry_and_stack_lifecycle() -> None:
    reg = build_default_effect_registry()
    assert len(reg.list_effects()) >= 12
    c = Clip(name="C", source_path="v.mp4", source_in=RationalTime(value=0, rate_num=30), source_out=RationalTime(value=60, rate_num=30), timeline_start=RationalTime(value=0, rate_num=30))
    e1 = reg.configure_on_clip(c, "color_correction", {"contrast": 1.2})
    e2 = reg.configure_on_clip(c, "fade_in", {"duration": 0.5})
    assert reg.validate_effect(e1) == []
    assert reg.validate_effect(Effect(effect_type="color_correction", parameters={"contrast": 9.9})) != []
    assert reg.set_enabled(c, e1.id, False) is True
    reg.reorder_stack(c, [e2.id, e1.id])
    assert c.effects[0].id == e2.id
    ser = reg.serialize_stack(c)
    c.effects.clear()
    reg.restore_stack(c, ser)
    assert len(c.effects) == 2


def test_keyframe_engine_interpolation_and_expressions() -> None:
    eff = Effect(effect_type="keyframed_zoom")
    k1 = add_keyframe(eff, "scale", 0.0, 1.0, interpolation="linear")
    k2 = add_keyframe(eff, "scale", 2.0, 1.4, interpolation="ease_in_out")
    assert evaluate_keyframes(eff.keyframes, "scale", 1.0) == pytest.approx(1.2)
    update_keyframe(eff, k2.id, new_value=1.6)
    assert evaluate_keyframes(eff.keyframes, "scale", 2.0) == pytest.approx(1.6)
    expr = to_ffmpeg_piecewise_expr(eff.keyframes, "scale")
    assert "between(t," in expr

    eff2 = Effect(effect_type="keyframed_zoom")
    assert copy_keyframes(eff, eff2, "scale") == 2
    reverse_keyframes(eff2, "scale", 2.0)
    assert evaluate_keyframes(eff2.keyframes, "scale", 0.0) == pytest.approx(1.6)
    assert remove_keyframe(eff, k1.id) is True


def test_advanced_timeline_operations_and_undo(tmp_path: Path) -> None:
    proj, _ = create_project("Adv Ops", tmp_path / "projects")
    ed = TimelineEditor(proj)
    vt = ed.project.get_active_timeline().tracks[0]
    c1 = Clip(name="C1", source_path="v1.mp4", source_in=RationalTime(value=30, rate_num=30), source_out=RationalTime(value=120, rate_num=30), timeline_start=RationalTime(value=0, rate_num=30))
    c2 = Clip(name="C2", source_path="v2.mp4", source_in=RationalTime(value=30, rate_num=30), source_out=RationalTime(value=120, rate_num=30), timeline_start=RationalTime(value=90, rate_num=30))
    ed.add_clip(vt.id, c1)
    ed.add_clip(vt.id, c2)

    # Ripple, Roll, Slip, Duplicate, Link/Unlink, Extract, Close Gaps
    ed.ripple_edit(vt.id, c1.id, new_source_out=RationalTime(value=90, rate_num=30))
    assert ed.project.get_active_timeline().tracks[0].clips[1].timeline_start.value == 60
    ed.roll_edit(vt.id, c1.id, c2.id, RationalTime(value=15, rate_num=30))
    ed.slip_edit(vt.id, c1.id, RationalTime(value=-10, rate_num=30))
    dup = ed.duplicate_clip(vt.id, c1.id)
    gid = ed.link_clips([c1.id, dup.id])
    assert gid
    ed.unlink_clip(vt.id, dup.id)
    ed.extract_edit(vt.id, dup.id)
    ed.close_gaps(vt.id)
    ed.set_track_state(vt.id, solo=True)
    assert ed.project.get_active_timeline().tracks[0].solo is True
    assert ed.snap_time(ed.project.get_active_timeline(), RationalTime(value=2, rate_num=30)).value == 0


def test_color_lut_text_time_transition_and_nle_bridges(tmp_path: Path) -> None:
    # Color & LUT
    assert len(build_color_correction_filters(ColorCorrectionParams(contrast=1.2, temperature=0.3))) == 2
    assert prompt_to_color_grade("Warm cinematic highlights with cool shadows").shadows_warmth < 0
    lut_file = generate_sample_cube_lut(tmp_path / "sample.cube", size=5)
    assert validate_cube_lut(lut_file) == lut_file.resolve()
    with pytest.raises(SecurityViolationError):
        validate_cube_lut("../evil.cube")
    assert get_color_management_status()["working_space"].startswith("Rec.709")

    # Text (English + Devanagari Hindi) & Injection blocking
    assert "drawtext=" in build_drawtext_filter(TextOverlayParams(text="नमस्ते RAIN"))
    with pytest.raises(SecurityViolationError):
        build_drawtext_filter(TextOverlayParams(text="Bad;Text"))

    # Time & Blend & Transitions
    assert build_atempo_chain(4.0) == ["atempo=2.0", "atempo=2.0"]
    assert "blend=all_mode=multiply" in build_blend_filter("multiply")
    tr = Transition(transition_type="wipe", duration=RationalTime(value=15, rate_num=30), outgoing_clip_id="a", incoming_clip_id="b", parameters={"style": "wipe_left"})
    assert resolve_xfade_name(tr) == "wipeleft"

    # NLE Bridges (MLT/Kdenlive + Resolve Free)
    proj, _ = create_project("Bridge", tmp_path / "projects")
    vt = proj.get_active_timeline().tracks[0]
    vt.clips.append(Clip(name="C1", source_path="v1.mp4", source_in=RationalTime(value=0, rate_num=30), source_out=RationalTime(value=60, rate_num=30), timeline_start=RationalTime(value=0, rate_num=30)))
    mlt_rep = export_mlt_kdenlive_xml(proj.get_active_timeline(), tmp_path / "proj.kdenlive")
    assert Path(mlt_rep.output_path).is_file()
    res_rep = export_for_davinci_resolve(proj.get_active_timeline(), tmp_path / "resolve")
    assert Path(res_rep.edl_path).is_file() and Path(res_rep.otio_path).is_file()


def test_prompt_based_effect_revisions(tmp_path: Path) -> None:
    proj, _ = create_project("Prompt Rev", tmp_path / "projects")
    ed = TimelineEditor(proj)
    vt, at = ed.project.get_active_timeline().tracks[0], ed.project.get_active_timeline().tracks[1]
    ed.add_clip(vt.id, Clip(name="C1", source_path="v1.mp4", source_in=RationalTime(value=0, rate_num=30), source_out=RationalTime(value=60, rate_num=30), timeline_start=RationalTime(value=0, rate_num=30)))
    ed.add_clip(vt.id, Clip(name="C2", source_path="v2.mp4", source_in=RationalTime(value=0, rate_num=30), source_out=RationalTime(value=60, rate_num=30), timeline_start=RationalTime(value=60, rate_num=30)))
    ed.add_clip(at.id, Clip(name="A1", source_path="a1.m4a", source_in=RationalTime(value=0, rate_num=30), source_out=RationalTime(value=120, rate_num=30), timeline_start=RationalTime(value=0, rate_num=30)))

    apply_prompt_revision(ed, "Increase contrast slightly")
    apply_prompt_revision(ed, "Add a slow zoom to the first clip")
    apply_prompt_revision(ed, "Replace the transition with a cross dissolve")
    apply_prompt_revision(ed, "Change the project to vertical format")
    apply_prompt_revision(ed, "Fade out the background music")
    apply_prompt_revision(ed, "Add a title at the beginning")
    assert ed.project.output_settings.width == 1080
    assert ed.project.output_settings.height == 1920
    assert len(ed.project.get_active_timeline().tracks[0].transitions) == 1
    apply_prompt_revision(ed, "Remove all transitions but preserve cuts")
    assert len(ed.project.get_active_timeline().tracks[0].transitions) == 0
