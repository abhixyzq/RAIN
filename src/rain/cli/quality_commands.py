"""CLI commands for `rain quality` (Phase 12 Quality Control, Repair & Regression Guard)."""

from __future__ import annotations

import argparse
import json

from rain.core.config import RainSettings
from rain.quality.inspector import RainInspector
from rain.quality.quality_cache import QualityHistoryStore
from rain.quality.regression_guard import compare_candidates
from rain.quality.repair_planner import build_repair_plan
from rain.quality.schemas import QualityInspectionRequest, UserFeedback


def register_quality_subcommands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    pq = subparsers.add_parser("quality", help="Output quality inspection, scorecard, repair plans, and comparison")
    qsub = pq.add_subparsers(dest="quality_cmd", required=True)
    qsub.add_parser("doctor", help="Inspect verified quality metrics and multimodal review status")

    qi = qsub.add_parser("inspect", help="Inspect a rendered video/audio output file")
    qi.add_argument("output", help="Path to rendered media file")
    qi.add_argument("--project", default="cli_inspect")
    qi.add_argument("--profile", default="product_ad")
    qi.add_argument("--width", type=int, default=None)
    qi.add_argument("--height", type=int, default=None)
    qi.add_argument("--duration", type=float, default=None)
    qi.add_argument("--no-audio", action="store_true")

    qc = qsub.add_parser("compare", help="Compare two rendered candidate outputs")
    qc.add_argument("output_a", help="Candidate A path")
    qc.add_argument("output_b", help="Candidate B path")

    qr = qsub.add_parser("repair-plan", help="Generate a dry-run RepairPlan for an output")
    qr.add_argument("output", help="Path to rendered media file")
    qr.add_argument("--width", type=int, default=None)
    qr.add_argument("--height", type=int, default=None)

    qh = qsub.add_parser("history", help="List persisted quality reports for a project")
    qh.add_argument("project", help="Project ID")

    qf = qsub.add_parser("feedback", help="Record scoped user feedback")
    qf.add_argument("project", help="Project ID")
    qf.add_argument("--notes", required=True)
    qf.add_argument("--approve", action="store_true")


def handle_quality_command(args: argparse.Namespace, settings: RainSettings) -> int:
    inspector = RainInspector()
    store = QualityHistoryStore(settings.cache_dir / "quality_history.db")

    if args.quality_cmd == "doctor":
        print(
            json.dumps(
                {
                    "deterministic_inspection": "VERIFIED",
                    "ffmpeg_ssim_psnr_ebur128": "VERIFIED",
                    "ai_metadata_review": "VERIFIED_WHEN_QUOTA_AVAILABLE",
                    "multimodal_cloud_visual_review": "BLOCKED" if not settings.allow_external_media_upload else "UNVERIFIED",
                    "external_media_upload_allowed": settings.allow_external_media_upload,
                },
                indent=2,
            )
        )
        return 0

    if args.quality_cmd == "inspect":
        res = inspector.inspect_output(
            QualityInspectionRequest(
                project_id=args.project,
                output_path=args.output,
                profile_id=args.profile,
                expected_width=args.width,
                expected_height=args.height,
                expected_duration_sec=args.duration,
                require_audio=not args.no_audio,
            )
        )
        print(res.model_dump_json(indent=2))
        return 0 if res.passed_mandatory_gates else 1

    if args.quality_cmd == "compare":
        ra = inspector.inspect_output(QualityInspectionRequest(project_id="cmp", output_path=args.output_a, require_audio=False))
        rb = inspector.inspect_output(QualityInspectionRequest(project_id="cmp", output_path=args.output_b, require_audio=False))
        print(compare_candidates(ra, rb).model_dump_json(indent=2))
        return 0

    if args.quality_cmd == "repair-plan":
        res = inspector.inspect_output(
            QualityInspectionRequest(
                project_id="dry_run",
                output_path=args.output,
                expected_width=args.width,
                expected_height=args.height,
            )
        )
        print(build_repair_plan(res).model_dump_json(indent=2))
        return 0

    if args.quality_cmd == "history":
        print(json.dumps([r.model_dump() for r in store.list_reports(args.project)], indent=2))
        return 0

    if args.quality_cmd == "feedback":
        fb = UserFeedback(project_id=args.project, approved=args.approve, notes=args.notes)
        store.save_feedback(fb)
        print(fb.model_dump_json(indent=2))
        return 0

    return 1
