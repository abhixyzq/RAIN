"""Controlled Execution Engine: Intent -> Strategy -> Storyboard -> Compile -> Validate -> Render."""

from __future__ import annotations

from pathlib import Path

from rain.ai.structured import EditingPlan
from rain.director.plan_compiler import compile_plan_to_timeline, evaluate_plan_capabilities
from rain.director.schemas import ExecutionReport
from rain.media.ffmpeg import FfmpegRunner
from rain.render.ffmpeg_backend import FfmpegRenderBackend
from rain.timeline.operations import TimelineEditor, validate_timeline
from rain.timeline.otio_adapter import export_otio_file
from rain.timeline.persistence import save_project


def execute_editing_plan(
    editing_plan: EditingPlan,
    editor: TimelineEditor,
    *,
    project_file: Path | None = None,
    render_output_path: Path | None = None,
    otio_output_path: Path | None = None,
    dry_run: bool = False,
    allow_partial_preview: bool = False,
    runner: FfmpegRunner | None = None,
) -> ExecutionReport:
    """Transactionally compile, validate, export, and render an EditingPlan with rollback on error."""
    snapshot = editor.project.model_dump_json()

    if dry_run:
        compiled = evaluate_plan_capabilities(editing_plan, editor.project)
        return ExecutionReport(
            project_id=editor.project.id,
            dry_run=True,
            timeline_valid=True,
            compiled_plan=compiled,
            executed_operations_count=0,
            partial_preview_authorized=allow_partial_preview,
            warnings=compiled.user_disclosures,
        )

    try:
        compiled, ops_count = compile_plan_to_timeline(
            editing_plan,
            editor,
            allow_partial_preview=allow_partial_preview,
        )
        tl = editor.project.get_active_timeline()
        errs = validate_timeline(tl)
        if errs:
            raise ValueError(f"Timeline validation failed: {errs}")

        if project_file is not None:
            save_project(editor.project, project_file)

        otio_path_str = None
        if otio_output_path is not None:
            export_otio_file(tl, otio_output_path)
            otio_path_str = str(otio_output_path.resolve())

        rendered_path_str = None
        render_dur = None
        encoder_used = None
        if render_output_path is not None:
            backend = FfmpegRenderBackend(runner=runner)
            r_res = backend.render(editor.project, render_output_path)
            rendered_path_str = r_res.output_path
            render_dur = r_res.duration_seconds
            encoder_used = r_res.encoder_used

        return ExecutionReport(
            project_id=editor.project.id,
            dry_run=False,
            timeline_valid=True,
            compiled_plan=compiled,
            executed_operations_count=ops_count,
            rendered_output_path=rendered_path_str,
            otio_export_path=otio_path_str,
            render_duration_seconds=render_dur,
            encoder_used=encoder_used,
            partial_preview_authorized=allow_partial_preview,
            warnings=compiled.user_disclosures,
        )
    except Exception:
        # Rollback project state cleanly on any failure
        from rain.timeline.models import Project

        editor.project = Project.model_validate_json(snapshot)
        raise
