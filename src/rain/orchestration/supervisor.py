"""RAIN Master Supervisor — Autonomous Multi-Agent Production & Causal AI-to-Render Engine."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable

from rain.ai.gateway import RainCloudGateway
from rain.ai.providers.base import ChatMessage, InferenceRequest
from rain.audio.sound_design import synthesize_procedural_sfx
from rain.core.config import RainSettings, load_settings
from rain.edit.color_grading import prompt_to_color_grade
from rain.media.assets import compute_full_sha256
from rain.media.ffmpeg import FfmpegRunner
from rain.media.scanner import inspect_media_file
from rain.motion.motion_render import render_motion_composition
from rain.motion.schemas import (
    MotionComposition,
    ParticleEmitter,
    RenderSpecification,
    TextLayer,
    TypographyStyle,
)
from rain.orchestration.adaptive_budget import compute_adaptive_token_budget, extract_and_validate_json
from rain.orchestration.agent_registry import AgentRegistry
from rain.orchestration.checkpoint_manager import CheckpointManager
from rain.orchestration.schemas import (
    AgentTask,
    ArtifactReference,
    DecisionRecord,
    ExecutionBudget,
    ProductionManifest,
    ProductionPlan,
    ProductionRequest,
    ProductionVerificationReport,
    TaskDependency,
    WorkflowCheckpoint,
    WorkflowEvent,
    WorkflowGraph,
)
from rain.orchestration.task_graph import validate_workflow_graph
from rain.render.ffmpeg_backend import FfmpegRenderBackend
from rain.timeline.models import Clip, Effect, RationalTime, Transition
from rain.timeline.operations import TimelineEditor
from rain.timeline.otio_adapter import export_otio_file
from rain.timeline.persistence import create_project


class RainSupervisor:
    """Coordinates logical agents, AI planning, checkpointing, rendering, and causal verification."""

    def __init__(
        self,
        *,
        settings: RainSettings | None = None,
        gateway: RainCloudGateway | None = None,
        checkpoint_db: Path | None = None,
        runner: FfmpegRunner | None = None,
    ) -> None:
        self.settings = settings or load_settings()
        self.gateway = gateway or RainCloudGateway(settings=self.settings)
        self.registry = AgentRegistry()
        self.checkpoints = CheckpointManager(checkpoint_db or (self.settings.cache_dir / "orchestration.db"))
        self.runner = runner or FfmpegRunner()

    def build_workflow_graph(self, request: ProductionRequest) -> WorkflowGraph:
        wf = WorkflowGraph(project_id=request.project_id)
        wid = wf.workflow_id
        pid = request.project_id
        wf.tasks = [
            AgentTask(task_id="footage_analysis", workflow_id=wid, project_id=pid, agent_role="footage_analyst", task_kind="analyze_sources", required_permission="READ_ONLY"),
            AgentTask(task_id="ai_creative_planning", workflow_id=wid, project_id=pid, agent_role="creative_director", task_kind="plan_production", required_permission="EXTERNAL_INFERENCE", dependencies=[TaskDependency(upstream_task_id="footage_analysis")], budget=ExecutionBudget(max_tokens=1600, max_retries=2)),
            AgentTask(task_id="audio_generation", workflow_id=wid, project_id=pid, agent_role="sound_engineer", task_kind="procedural_audio", required_permission="GENERATE_ASSET", dependencies=[TaskDependency(upstream_task_id="ai_creative_planning")]),
            AgentTask(task_id="motion_overlay", workflow_id=wid, project_id=pid, agent_role="motion_designer", task_kind="render_motion", required_permission="RENDER_OUTPUT", dependencies=[TaskDependency(upstream_task_id="ai_creative_planning")]),
            AgentTask(task_id="timeline_and_render", workflow_id=wid, project_id=pid, agent_role="render_agent", task_kind="compile_and_render", required_permission="RENDER_OUTPUT", dependencies=[TaskDependency(upstream_task_id="audio_generation"), TaskDependency(upstream_task_id="motion_overlay")]),
            AgentTask(task_id="quality_verification", workflow_id=wid, project_id=pid, agent_role="quality_inspector", task_kind="verify_output", required_permission="READ_ONLY", dependencies=[TaskDependency(upstream_task_id="timeline_and_render")]),
        ]
        errs = validate_workflow_graph(wf)
        if errs:
            raise ValueError("; ".join(errs))
        return wf

    def _run_ai_plan(
        self,
        request: ProductionRequest,
        footage_summary: list[dict[str, Any]],
        *,
        candidates: list[tuple[str, str]] | None = None,
    ) -> tuple[ProductionPlan, dict[str, Any]]:
        if request.constraints.allow_paid:
            raise PermissionError("Paid AI inference is permanently prohibited.")
        if not self.registry.authorize_tool_permission("creative_director", "EXTERNAL_INFERENCE"):
            raise PermissionError("creative_director lacks EXTERNAL_INFERENCE permission.")

        cand_list = candidates or [
            ("openrouter", "openrouter/free"),
            ("groq", "llama-3.1-8b-instant"),
        ]
        schema_hint = (
            "Return ONLY valid JSON matching these keys: "
            "theme (str), pacing_style ('calm'|'balanced'|'energetic'), "
            "shot_order_indices (list of 0-based ints), shot_duration_sec (float 2.0..12.0), "
            "title_text (str), title_color_rgba ([r,g,b,255]), "
            "color_grade_prompt (str), transition_type ('crossfade'|'wipe'|'fade'), "
            "particle_count (int 0..80), music_gain_db (float -18..0), closing_text (str)."
        )
        user_msg = (
            f"Objective: {request.objective.prompt}\n"
            f"Available source clips (count={len(footage_summary)}): {json.dumps(footage_summary)}"
        )

        last_err = ""
        total_req = 0
        p_toks = 0
        c_toks = 0
        r_toks = 0

        for attempt in range(max(1, request.constraints.max_ai_retries + 1)):
            budget = compute_adaptive_token_budget(schema_complexity="medium", is_reasoning_model=True, retry_attempt=attempt)
            req = InferenceRequest(
                model_id=cand_list[0][1],
                provider_id=cand_list[0][0],
                messages=[
                    ChatMessage(role="system", content=schema_hint),
                    ChatMessage(role="user", content=user_msg),
                ],
                temperature=0.25,
                max_tokens=budget["max_tokens"],
            )
            res = self.gateway.execute_with_failover(cand_list, req, project_id=request.project_id, use_cache=False)
            total_req += len(res.attempts)
            p_toks += res.response.usage.prompt_tokens or 0
            c_toks += res.response.usage.completion_tokens or 0
            r_toks += res.response.usage.reasoning_tokens or 0
            try:
                plan = extract_and_validate_json(res.response.content, ProductionPlan)
                # Ground shot indices to actual available footage count
                n_src = max(1, len(footage_summary))
                plan.shot_order_indices = [i % n_src for i in (plan.shot_order_indices or [0])]
                return plan, {
                    "provider_id": res.response.provider_id,
                    "model_id": res.response.model_id,
                    "api_requests": total_req,
                    "prompt_tokens": p_toks,
                    "completion_tokens": c_toks,
                    "reasoning_tokens": r_toks,
                    "raw_content": res.response.content,
                }
            except Exception as exc:
                last_err = str(exc)
        raise RuntimeError(f"AI structured planning failed after bounded retries: {last_err}")

    def execute_production(
        self,
        request: ProductionRequest,
        *,
        candidates: list[tuple[str, str]] | None = None,
        interrupt_after_task: str | None = None,
        resume_workflow_id: str | None = None,
    ) -> ProductionManifest:
        """Execute (or resume) a stateful AI-directed video production workflow."""
        proj_dir = Path(request.project_dir).resolve()
        proj_dir.mkdir(parents=True, exist_ok=True)

        cp = self.checkpoints.load_checkpoint(resume_workflow_id) if resume_workflow_id else None
        if cp is not None:
            wf_id = cp.workflow_id
            completed = set(cp.completed_task_ids)
            outputs = dict(cp.task_outputs)
            events: list[WorkflowEvent] = [WorkflowEvent(event_type="WORKFLOW_RESUMED", workflow_id=wf_id, message=f"Resumed from checkpoint with {len(completed)} completed tasks.")]
        else:
            wf = self.build_workflow_graph(request)
            wf_id = wf.workflow_id
            completed = set()
            outputs = {}
            cp = WorkflowCheckpoint(
                workflow_id=wf_id,
                project_id=request.project_id,
                state="RUNNING",
                pending_task_ids=[t.task_id for t in wf.tasks],
            )
            self.checkpoints.save_checkpoint(cp)
            events = [WorkflowEvent(event_type="WORKFLOW_CREATED", workflow_id=wf_id, message="Workflow graph created.")]

        manifest = (
            self.checkpoints.load_manifest(wf_id)
            if resume_workflow_id
            else None
        ) or ProductionManifest(
            workflow_id=wf_id,
            project_id=request.project_id,
            objective_prompt=request.objective.prompt,
            state="RUNNING",
        )

        # 1. Footage Analysis
        if "footage_analysis" not in completed:
            src_info = []
            src_hashes = {}
            for sp in request.source_video_paths:
                insp = inspect_media_file(sp, runner=self.runner)
                sha = compute_full_sha256(Path(sp))
                src_hashes[sp] = sha
                src_info.append({"path": sp, "duration_seconds": insp.duration_seconds, "width": insp.width, "height": insp.height})
            outputs["footage_analysis"] = {"sources": src_info, "hashes": src_hashes}
            completed.add("footage_analysis")
            cp.completed_task_ids = sorted(completed)
            cp.task_outputs = outputs
            cp.artifact_hashes.update(src_hashes)
            self.checkpoints.save_checkpoint(cp)
            events.append(WorkflowEvent(event_type="TASK_COMPLETED", workflow_id=wf_id, task_id="footage_analysis", message=f"Analyzed {len(src_info)} source assets."))
            if interrupt_after_task == "footage_analysis":
                cp.state = "PARTIALLY_COMPLETED"
                manifest.state = "PARTIALLY_COMPLETED"
                manifest.events = events
                self.checkpoints.save_checkpoint(cp)
                self.checkpoints.save_manifest(manifest)
                return manifest

        # 2. AI Creative Planning
        if "ai_creative_planning" not in completed:
            plan, ai_meta = self._run_ai_plan(request, outputs["footage_analysis"]["sources"], candidates=candidates)
            outputs["ai_creative_planning"] = {"plan": plan.model_dump(), "ai_meta": ai_meta}
            completed.add("ai_creative_planning")
            manifest.provider_id = ai_meta["provider_id"]
            manifest.model_id = ai_meta["model_id"]
            manifest.api_requests += ai_meta["api_requests"]
            manifest.prompt_tokens += ai_meta["prompt_tokens"]
            manifest.completion_tokens += ai_meta["completion_tokens"]
            manifest.reasoning_tokens += ai_meta["reasoning_tokens"]
            manifest.plan = plan
            for field_name in ("shot_order_indices", "shot_duration_sec", "title_text", "title_color_rgba", "color_grade_prompt", "transition_type", "particle_count", "music_gain_db"):
                manifest.decisions.append(
                    DecisionRecord(
                        parameter=field_name,
                        value=getattr(plan, field_name),
                        origin="AI_GENERATED",
                        provider_id=ai_meta["provider_id"],
                        model_id=ai_meta["model_id"],
                    )
                )
            cp.completed_task_ids = sorted(completed)
            cp.task_outputs = outputs
            self.checkpoints.save_checkpoint(cp)
            self.checkpoints.save_manifest(manifest)
            events.append(WorkflowEvent(event_type="TASK_COMPLETED", workflow_id=wf_id, task_id="ai_creative_planning", message=f"AI plan validated via {ai_meta['provider_id']}/{ai_meta['model_id']}."))
            if interrupt_after_task == "ai_creative_planning":
                cp.state = "PARTIALLY_COMPLETED"
                manifest.state = "PARTIALLY_COMPLETED"
                manifest.events = events
                self.checkpoints.save_checkpoint(cp)
                self.checkpoints.save_manifest(manifest)
                return manifest

        plan = ProductionPlan.model_validate(outputs["ai_creative_planning"]["plan"])

        # 3. Procedural Audio Generation
        if "audio_generation" not in completed:
            audio_p = proj_dir / "audio_bed.wav"
            synthesize_procedural_sfx("ambient_pad", audio_p, duration_sec=request.objective.target_duration_seconds)
            outputs["audio_generation"] = {"audio_path": str(audio_p)}
            completed.add("audio_generation")
            manifest.artifacts.append(ArtifactReference(name="audio_bed", file_path=str(audio_p), sha256=compute_full_sha256(audio_p), origin="PROCEDURAL"))
            cp.completed_task_ids = sorted(completed)
            cp.task_outputs = outputs
            self.checkpoints.save_checkpoint(cp)
            events.append(WorkflowEvent(event_type="ARTIFACT_CREATED", workflow_id=wf_id, task_id="audio_generation", message="Generated procedural ambient audio bed."))

        # 4. Motion Overlay Composition (Causally driven by AI title_text, title_color_rgba, particle_count)
        if "motion_overlay" not in completed:
            ov_p = proj_dir / "title_overlay.mp4"
            comp = MotionComposition(
                name="AI Motion Title",
                width=request.objective.target_width,
                height=request.objective.target_height,
                fps=float(request.objective.fps),
                duration_seconds=min(4.0, request.objective.target_duration_seconds),
                transparent_bg=False,
                background_rgba=(16, 20, 32, 255),
                layers=[
                    ParticleEmitter(name="AIParticles", particle_style="light_orbs", max_particles=max(1, plan.particle_count), visible=(plan.particle_count > 0), order=0),
                    TextLayer(
                        name="AITitle",
                        text=plan.title_text,
                        x=request.objective.target_width / 2.0,
                        y=request.objective.target_height / 2.0,
                        kinetic_mode="scale_pop",
                        style=TypographyStyle(font_size=72, color_rgba=plan.title_color_rgba, outline_width=2),
                        order=1,
                    ),
                ],
            )
            render_motion_composition(comp, RenderSpecification(output_path=str(ov_p), format="mp4", use_qsv=True), runner=self.runner)
            outputs["motion_overlay"] = {"motion_path": str(ov_p)}
            completed.add("motion_overlay")
            manifest.artifacts.append(ArtifactReference(name="motion_intro", file_path=str(ov_p), sha256=compute_full_sha256(ov_p), origin="PROCEDURAL"))
            cp.completed_task_ids = sorted(completed)
            cp.task_outputs = outputs
            self.checkpoints.save_checkpoint(cp)
            events.append(WorkflowEvent(event_type="ARTIFACT_CREATED", workflow_id=wf_id, task_id="motion_overlay", message="Rendered AI-configured motion intro."))

        # 5. Canonical Timeline Compilation & Final Render
        if "timeline_and_render" not in completed:
            fps = request.objective.fps
            proj, _ = create_project(
                f"Workflow {wf_id}",
                proj_dir / "projects",
                width=request.objective.target_width,
                height=request.objective.target_height,
                fps_num=fps,
            )
            ed = TimelineEditor(proj)
            vt = ed.project.get_active_timeline().tracks[0]
            at = ed.project.get_active_timeline().tracks[1]

            grade = prompt_to_color_grade(plan.color_grade_prompt)
            sources = outputs["footage_analysis"]["sources"]
            cursor_sec = 0.0
            clip_ids: list[str] = []

            # Opening AI motion title clip
            intro_dur = min(3.0, request.objective.target_duration_seconds * 0.25)
            ed.add_clip(
                vt.id,
                Clip(
                    id="c_intro",
                    name="AITitleIntro",
                    source_path=outputs["motion_overlay"]["motion_path"],
                    source_in=RationalTime(value=0, rate_num=fps),
                    source_out=RationalTime.from_seconds(intro_dur, fps),
                    timeline_start=RationalTime(value=0, rate_num=fps),
                ),
            )
            clip_ids.append("c_intro")
            cursor_sec += intro_dur

            for seq_i, src_idx in enumerate(plan.shot_order_indices):
                if cursor_sec >= request.objective.target_duration_seconds - 0.5:
                    break
                s_entry = sources[src_idx % len(sources)]
                avail = float(s_entry.get("duration_seconds") or 4.0)
                dur = min(avail, plan.shot_duration_sec, request.objective.target_duration_seconds - cursor_sec)
                if dur < 0.8:
                    continue
                cid = f"c_shot_{seq_i}"
                ed.add_clip(
                    vt.id,
                    Clip(
                        id=cid,
                        name=f"Shot_{seq_i}",
                        source_path=s_entry["path"],
                        source_in=RationalTime(value=0, rate_num=fps),
                        source_out=RationalTime.from_seconds(dur, fps),
                        timeline_start=RationalTime.from_seconds(cursor_sec, fps),
                        effects=[Effect(effect_type="color_grade", parameters=grade.model_dump(), order=0)],
                    ),
                )
                if clip_ids and dur >= 1.2:
                    ed.add_transition(
                        vt.id,
                        Transition(
                            transition_type=plan.transition_type,
                            duration=RationalTime.from_seconds(0.4, fps),
                            outgoing_clip_id=clip_ids[-1],
                            incoming_clip_id=cid,
                        ),
                    )
                clip_ids.append(cid)
                cursor_sec += dur

            ed.add_clip(
                at.id,
                Clip(
                    id="a_bg",
                    name="Soundtrack",
                    source_path=outputs["audio_generation"]["audio_path"],
                    source_in=RationalTime(value=0, rate_num=fps),
                    source_out=RationalTime.from_seconds(max(1.0, cursor_sec - 0.5), fps),
                    timeline_start=RationalTime(value=0, rate_num=fps),
                    volume=max(0.1, min(1.0, 10.0 ** (plan.music_gain_db / 20.0))),
                ),
            )

            out_mp4 = proj_dir / "final_production.mp4"
            r_res = FfmpegRenderBackend(runner=self.runner).render(ed.project, out_mp4)
            otio_p = proj_dir / "production_timeline.otio"
            export_otio_file(ed.project.get_active_timeline(), otio_p)

            outputs["timeline_and_render"] = {"output_mp4": r_res.output_path, "otio_path": str(otio_p)}
            completed.add("timeline_and_render")
            manifest.artifacts.append(ArtifactReference(name="final_mp4", file_path=r_res.output_path, sha256=compute_full_sha256(Path(r_res.output_path)), origin="AI_GENERATED"))
            manifest.artifacts.append(ArtifactReference(name="otio_timeline", file_path=str(otio_p), sha256=compute_full_sha256(otio_p), origin="AI_GENERATED"))
            cp.completed_task_ids = sorted(completed)
            cp.task_outputs = outputs
            self.checkpoints.save_checkpoint(cp)
            events.append(WorkflowEvent(event_type="RENDER_COMPLETED", workflow_id=wf_id, task_id="timeline_and_render", message=f"Rendered {r_res.output_path}."))

        # 6. Quality & Source-Integrity Verification
        out_mp4 = outputs["timeline_and_render"]["output_mp4"]
        insp = inspect_media_file(out_mp4, runner=self.runner)
        orig_hashes = outputs["footage_analysis"]["hashes"]
        integrity_ok = all(compute_full_sha256(Path(p)) == h for p, h in orig_hashes.items())
        ver = ProductionVerificationReport(
            valid=(insp.status == "valid" and integrity_ok),
            output_path=out_mp4,
            width=insp.width,
            height=insp.height,
            duration_seconds=insp.duration_seconds,
            has_video=bool(insp.video_codec),
            has_audio=bool(insp.audio_codec),
            source_integrity_preserved=integrity_ok,
        )
        completed.add("quality_verification")
        cp.completed_task_ids = sorted(completed)
        cp.pending_task_ids = []
        cp.state = "VERIFIED" if ver.valid else "FAILED"
        manifest.state = cp.state
        manifest.verification = ver
        manifest.events = events
        self.checkpoints.save_checkpoint(cp)
        self.checkpoints.save_manifest(manifest)
        return manifest
