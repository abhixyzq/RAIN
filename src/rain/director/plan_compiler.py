"""Capability-Aware Canonical Editing Plan Compiler (Phase 05)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rain.ai.structured import (
    CreativeConstraints,
    CreativeIntent,
    EditingInstruction,
    EditingObjective,
    EditingPlan,
    resolve_plan_asset_references,
)
from rain.director.schemas import (
    CapabilityCompiledPlan,
    CompiledOperationStatus,
    CompiledStepResult,
    CreativeBrief,
    Storyboard,
)
from rain.timeline.models import Clip, Effect, Marker, Project, RationalTime
from rain.timeline.operations import TimelineEditor, validate_timeline

_SUPPORTED_COMPILER_OPS = {
    "inspect_media",
    "add_clip",
    "trim_clip",
    "split_clip",
    "reorder_clips",
    "set_volume",
    "add_fade",
    "add_marker",
    "validate_timeline",
}


def compile_storyboard_to_editing_plan(
    storyboard: Storyboard,
    brief: CreativeBrief,
    project: Project,
    *,
    include_audio: bool = True,
) -> EditingPlan:
    """Deterministically compile a grounded Storyboard into a canonical EditingPlan."""
    instructions: list[EditingInstruction] = []
    step_idx = 1

    for idx, sc in enumerate(storyboard.scenes):
        effs: list[dict[str, Any]] = []
        if idx == 0:
            effs.append({"effect_type": "fade_in", "duration": 0.25})
        if idx == len(storyboard.scenes) - 1:
            effs.append({"effect_type": "fade_out", "duration": 0.25})

        instructions.append(
            EditingInstruction(
                step_index=step_idx,
                operation="add_clip",
                target_id=sc.source_asset_id,
                parameters={
                    "track_kind": "video",
                    "name": sc.scene_id,
                    "source_in": sc.source_start_seconds,
                    "source_out": sc.source_end_seconds,
                    "timeline_start": sc.timeline_start_seconds,
                    "effects": effs,
                },
                supported_in_current_phase=True,
                notes=sc.narrative_objective,
            )
        )
        step_idx += 1

    if include_audio:
        audio_refs = [m for m in project.media_references if m.media_type == "audio"]
        if audio_refs and storyboard.total_duration_seconds > 0:
            aud = audio_refs[0]
            aud_dur = min(storyboard.total_duration_seconds, aud.duration_seconds or storyboard.total_duration_seconds)
            instructions.append(
                EditingInstruction(
                    step_index=step_idx,
                    operation="add_clip",
                    target_id=aud.asset_id,
                    parameters={
                        "track_kind": "audio",
                        "name": "Project Audio",
                        "source_in": 0.0,
                        "source_out": round(aud_dur, 3),
                        "timeline_start": 0.0,
                        "volume": 0.6,
                    },
                    supported_in_current_phase=True,
                    notes="Include project audio track",
                )
            )
            step_idx += 1

    for req_feat in brief.unsupported_requirements:
        instructions.append(
            EditingInstruction(
                step_index=step_idx,
                operation="unsupported_future_step",
                target_id="",
                parameters={"requested_feature": req_feat},
                supported_in_current_phase=False,
                notes=f"Requested feature '{req_feat}' is not supported by Phase 05 renderer.",
            )
        )
        step_idx += 1

    instructions.append(
        EditingInstruction(
            step_index=step_idx,
            operation="validate_timeline",
            supported_in_current_phase=True,
            notes="Validate compiled timeline",
        )
    )

    return EditingPlan(
        plan_id=f"plan-{storyboard.storyboard_id[:8]}",
        intent=CreativeIntent(
            goal=brief.primary_objective,
            domain=brief.genre,
            constraints=CreativeConstraints(
                local_only=True,
                zero_cost_only=True,
                use_only_user_footage=not brief.allow_external_assets,
                target_duration_seconds=brief.target_duration_seconds,
                required_languages=brief.detected_languages,
            ),
            requested_unsupported_features=list(brief.unsupported_requirements),
        ),
        objectives=[
            EditingObjective(objective_id="obj-1", description=brief.primary_objective, priority=1)
        ],
        instructions=instructions,
        unsupported_requests=list(brief.unsupported_requirements),
        requires_user_approval=True,
    )


def evaluate_plan_capabilities(plan: EditingPlan, project: Project) -> CapabilityCompiledPlan:
    """Classify every planned instruction by capability status without silently dropping unsupported steps."""
    resolved_plan, res_errs = resolve_plan_asset_references(plan, project)
    ref_map = {m.asset_id: m for m in project.media_references}
    tl_clip_ids = {c.id for t in project.get_active_timeline().tracks for c in t.clips}

    all_steps: list[CompiledStepResult] = []
    exec_steps: list[CompiledStepResult] = []
    pending_steps: list[CompiledStepResult] = []
    missing_assets: list[str] = []
    limitations: list[str] = list(res_errs)

    for instr in resolved_plan.instructions:
        if not instr.supported_in_current_phase or instr.operation == "unsupported_future_step":
            res = CompiledStepResult(
                step_index=instr.step_index,
                operation=instr.operation,
                target_id=instr.target_id,
                status=CompiledOperationStatus.UNSUPPORTED,
                reason=instr.notes or f"Operation '{instr.operation}' requires a future RAIN engine.",
            )
            all_steps.append(res)
            pending_steps.append(res)
            limitations.append(res.reason)
            continue

        if instr.operation not in _SUPPORTED_COMPILER_OPS:
            res = CompiledStepResult(
                step_index=instr.step_index,
                operation=instr.operation,
                target_id=instr.target_id,
                status=CompiledOperationStatus.UNSUPPORTED,
                reason=f"Operation '{instr.operation}' is not supported by canonical compiler.",
            )
            all_steps.append(res)
            pending_steps.append(res)
            continue

        if instr.operation == "add_clip":
            ref = ref_map.get(instr.target_id)
            if ref is None:
                res = CompiledStepResult(
                    step_index=instr.step_index,
                    operation=instr.operation,
                    target_id=instr.target_id,
                    status=CompiledOperationStatus.MISSING_ASSET,
                    reason=f"Asset '{instr.target_id}' not found in project media_references.",
                )
                all_steps.append(res)
                missing_assets.append(instr.target_id)
                continue

            s_in = float(instr.parameters.get("source_in", 0.0))
            s_out = float(instr.parameters.get("source_out", ref.duration_seconds or 1.0))
            max_dur = ref.duration_seconds
            if s_in < 0 or s_out <= s_in or (max_dur is not None and s_out > max_dur + 0.15):
                res = CompiledStepResult(
                    step_index=instr.step_index,
                    operation=instr.operation,
                    target_id=instr.target_id,
                    status=CompiledOperationStatus.INVALID_PARAMETERS,
                    reason=f"Invalid source range [{s_in}, {s_out}] for asset duration {max_dur}s.",
                )
                all_steps.append(res)
                limitations.append(res.reason)
                continue

        if instr.operation in {"trim_clip", "split_clip", "set_volume", "add_fade"} and instr.target_id:
            if instr.target_id not in tl_clip_ids and instr.target_id not in ref_map:
                res = CompiledStepResult(
                    step_index=instr.step_index,
                    operation=instr.operation,
                    target_id=instr.target_id,
                    status=CompiledOperationStatus.MISSING_ASSET,
                    reason=f"Target '{instr.target_id}' not found on timeline or media references.",
                )
                all_steps.append(res)
                missing_assets.append(instr.target_id)
                continue

        res = CompiledStepResult(
            step_index=instr.step_index,
            operation=instr.operation,
            target_id=instr.target_id,
            status=CompiledOperationStatus.EXECUTABLE,
            canonical_action=f"timeline.{instr.operation}",
        )
        all_steps.append(res)
        exec_steps.append(res)

    fully_exec = (len(pending_steps) == 0) and (len(missing_assets) == 0) and not any(
        s.status == CompiledOperationStatus.INVALID_PARAMETERS for s in all_steps
    )
    disclosures: list[str] = []
    if pending_steps:
        disclosures.append(
            f"{len(pending_steps)} requested operation(s) cannot be rendered in Phase 05 and require explicit partial preview authorization."
        )

    return CapabilityCompiledPlan(
        plan_id=resolved_plan.plan_id,
        all_steps=all_steps,
        executable_steps=exec_steps,
        pending_advanced_operations=pending_steps,
        missing_assets=missing_assets,
        technical_limitations=list(dict.fromkeys(limitations)),
        user_disclosures=disclosures,
        fully_executable=fully_exec,
    )


def compile_plan_to_timeline(
    editing_plan: EditingPlan,
    editor: TimelineEditor,
    *,
    allow_partial_preview: bool = False,
) -> tuple[CapabilityCompiledPlan, int]:
    """Compile validated instructions into transactional TimelineEditor operations."""
    resolved_plan, _ = resolve_plan_asset_references(editing_plan, editor.project)
    compiled = evaluate_plan_capabilities(resolved_plan, editor.project)

    if compiled.missing_assets or any(
        s.status == CompiledOperationStatus.INVALID_PARAMETERS for s in compiled.all_steps
    ):
        raise ValueError(f"Cannot compile plan with missing assets or invalid parameters: {compiled.technical_limitations}")

    if compiled.pending_advanced_operations and not allow_partial_preview:
        raise PermissionError(
            "Plan contains unsupported operations; pass allow_partial_preview=True to compile an explicitly authorized partial preview."
        )

    tl = editor.project.get_active_timeline()
    fps_num, fps_den = tl.frame_rate_num, tl.frame_rate_den
    v_track = next((t for t in tl.tracks if t.kind == "video"), None) or editor.add_track("V1", "video")
    a_track = next((t for t in tl.tracks if t.kind == "audio"), None) or editor.add_track("A1", "audio")
    ref_map = {m.asset_id: m for m in editor.project.media_references}

    exec_indices = {s.step_index for s in compiled.executable_steps}
    executed = 0

    for instr in resolved_plan.instructions:
        if instr.step_index not in exec_indices:
            continue

        if instr.operation == "add_clip":
            ref = ref_map[instr.target_id]
            kind = instr.parameters.get("track_kind", "audio" if ref.media_type == "audio" else "video")
            target_track = a_track if kind == "audio" else v_track
            s_in = RationalTime.from_seconds(float(instr.parameters.get("source_in", 0.0)), fps_num, fps_den)
            s_out = RationalTime.from_seconds(float(instr.parameters.get("source_out", ref.duration_seconds or 1.0)), fps_num, fps_den)
            t_start = RationalTime.from_seconds(float(instr.parameters.get("timeline_start", 0.0)), fps_num, fps_den)
            effs = [
                Effect(effect_type=str(e["effect_type"]), parameters={"duration": float(e.get("duration", 0.25))})
                for e in (instr.parameters.get("effects") or [])
                if isinstance(e, dict) and e.get("effect_type") in {"fade_in", "fade_out"}
            ]
            clip = Clip(
                name=str(instr.parameters.get("name") or Path(ref.file_path).stem),
                asset_id=ref.asset_id,
                source_path=ref.file_path,
                source_in=s_in,
                source_out=s_out,
                timeline_start=t_start,
                speed=float(instr.parameters.get("speed", 1.0)),
                volume=float(instr.parameters.get("volume", 1.0)),
                effects=effs,
            )
            editor.add_clip(target_track.id, clip)
            executed += 1
        elif instr.operation == "add_marker":
            t_sec = float(instr.parameters.get("time_seconds", 0.0))
            editor.add_marker(
                Marker(
                    name=str(instr.parameters.get("name") or "Marker"),
                    time=RationalTime.from_seconds(t_sec, fps_num, fps_den),
                )
            )
            executed += 1
        elif instr.operation == "validate_timeline":
            errs = validate_timeline(editor.project.get_active_timeline())
            if errs:
                raise ValueError(f"Compiled timeline validation failed: {errs}")
            executed += 1

    return compiled, executed
