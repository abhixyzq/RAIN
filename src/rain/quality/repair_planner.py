"""Typed Repair Planner & Controlled Repair Executor (Never Executes Arbitrary Code)."""

from __future__ import annotations

from pathlib import Path

from rain.audio.audio_mastering import MASTERING_PRESETS
from rain.core.security import assert_not_source_media, validate_local_path
from rain.media.ffmpeg import FfmpegRunner
from rain.quality.quality_profiles import get_quality_profile
from rain.quality.schemas import (
    QualityInspectionResult,
    RepairOperation,
    RepairPlan,
    RepairRecommendation,
    RepairResult,
)
from rain.render.ffmpeg_backend import FfmpegRenderBackend
from rain.timeline.models import Effect, Project
from rain.timeline.operations import TimelineEditor
from rain.timeline.persistence import load_project, save_project


def build_repair_plan(
    inspection: QualityInspectionResult,
    *,
    ai_recommendations: list[RepairRecommendation] | None = None,
) -> RepairPlan:
    """Create a validated RepairPlan from measured defects and optional AI recommendations."""
    recs: list[RepairRecommendation] = []
    profile = get_quality_profile("product_ad")

    for d in inspection.defects:
        if not d.auto_repairable:
            continue
        ops: list[RepairOperation] = []
        if "attenuate_audio_gain" in d.suggested_operations:
            ops.append(RepairOperation(target_defect_id=d.defect_id, action_type="attenuate_audio_gain", parameters={"volume": 0.45}))
        if "normalize_audio_loudness" in d.suggested_operations:
            ops.append(RepairOperation(target_defect_id=d.defect_id, action_type="normalize_audio_loudness", parameters={"target_lufs": profile.target_lufs}))
        if "fix_export_resolution" in d.suggested_operations:
            exp = str(d.evidence.expected_value or "1920x1080")
            w_s, h_s = exp.split("x")
            ops.append(RepairOperation(target_defect_id=d.defect_id, action_type="fix_export_resolution", parameters={"width": int(w_s), "height": int(h_s)}))
        if "clamp_text_to_safe_area" in d.suggested_operations:
            ops.append(RepairOperation(target_defect_id=d.defect_id, action_type="clamp_text_to_safe_area", parameters={"position": "lower_third"}))
        if ops:
            recs.append(
                RepairRecommendation(
                    defect_id=d.defect_id,
                    rationale=d.summary,
                    origin="DETERMINISTIC_MEASUREMENT",
                    operations=ops,
                )
            )

    if ai_recommendations:
        recs.extend(ai_recommendations)

    return RepairPlan(project_id=inspection.project_id, recommendations=recs, estimated_cost_usd=0.0)


def execute_repair_plan(
    project: Project,
    plan: RepairPlan,
    output_path: Path | str,
    *,
    runner: FfmpegRunner | None = None,
) -> RepairResult:
    """Apply typed RepairOperations transactionally to `project` and render `output_path`."""
    out_p = validate_local_path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    ed = TimelineEditor(project)
    applied: list[str] = []

    for rec in plan.recommendations:
        for op in rec.operations:
            if op.action_type == "fix_export_resolution":
                w = int(op.parameters.get("width", 1920))
                h = int(op.parameters.get("height", 1080))
                def _fix_res(p: Project) -> dict[str, int]:
                    p.output_settings.width = w
                    p.output_settings.height = h
                    tl = p.get_active_timeline()
                    tl.width = w
                    tl.height = h
                    return {"w": w, "h": h}
                ed._apply_transaction("repair_resolution", f"Set output resolution to {w}x{h}", _fix_res)
                applied.append(f"fix_export_resolution({w}x{h})")

            elif op.action_type == "attenuate_audio_gain":
                vol = float(op.parameters.get("volume", 0.45))
                def _atten(p: Project) -> dict[str, float]:
                    tl = p.get_active_timeline()
                    for tr in tl.tracks:
                        for c in tr.clips:
                            c.volume = max(0.05, min(1.0, c.volume * vol))
                    return {"vol_mult": vol}
                ed._apply_transaction("repair_audio_gain", f"Attenuated clip volumes by {vol}", _atten)
                applied.append(f"attenuate_audio_gain({vol})")

            elif op.action_type == "normalize_audio_loudness":
                lufs = float(op.parameters.get("target_lufs", -14.0))
                def _norm(p: Project) -> dict[str, float]:
                    tl = p.get_active_timeline()
                    for tr in tl.tracks:
                        if tr.clips:
                            tr.clips[0].effects.append(Effect(effect_type="audio_loudnorm", parameters={"target_lufs": lufs}, order=len(tr.clips[0].effects)))
                            break
                    return {"target_lufs": lufs}
                ed._apply_transaction("repair_loudnorm", f"Added audio_loudnorm target={lufs}", _norm)
                applied.append(f"normalize_audio_loudness({lufs})")

            elif op.action_type == "clamp_text_to_safe_area":
                pos = str(op.parameters.get("position", "lower_third"))
                def _clamp(p: Project) -> dict[str, str]:
                    tl = p.get_active_timeline()
                    for tr in tl.tracks:
                        for c in tr.clips:
                            for eff in c.effects:
                                if eff.effect_type == "text_overlay":
                                    eff.parameters["position"] = pos
                    return {"position": pos}
                ed._apply_transaction("repair_safe_area", f"Clamped text overlay to {pos}", _clamp)
                applied.append(f"clamp_text_to_safe_area({pos})")

            elif op.action_type == "close_timeline_gaps":
                vt = ed.project.get_active_timeline().tracks[0]
                ed.close_gaps(vt.id)
                applied.append("close_timeline_gaps")

    if not applied:
        return RepairResult(plan_id=plan.plan_id, applied_operations=[], accepted=False, reason="No applicable repair operations.")

    res = FfmpegRenderBackend(runner=runner or FfmpegRunner()).render(ed.project, out_p)
    return RepairResult(
        plan_id=plan.plan_id,
        applied_operations=applied,
        repaired_output_path=res.output_path,
        accepted=True,
        reason="Repair rendered and ready for regression check.",
    )
