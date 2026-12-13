"""CLI subcommands for `rain vision ...` (Phase 04)."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path

from rain.core.config import RainSettings
from rain.media.scanner import inspect_media_file
from rain.timeline.persistence import load_project
from rain.vision.footage_index import FootageKnowledgeIndex, FootageSearchQuery
from rain.vision.intelligence_pipeline import analyze_media_asset
from rain.vision.jobs import AnalysisJobEngine
from rain.vision.reference_analyzer import analyze_reference_video
from rain.vision.scene_detector import detect_scenes


def register_vision_subcommands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Attach `rain vision ...` subcommands to the root parser."""
    vp = subparsers.add_parser("vision", help="Footage understanding, scene detection, quality, and search")
    vsub = vp.add_subparsers(dest="vision_cmd", required=True)

    vsub.add_parser("doctor", help="Check Phase 04 vision dependencies & capability statuses")

    va = vsub.add_parser("analyze", help="Analyze a local video/audio file (offline deterministic)")
    va.add_argument("asset", help="Path to local media file")
    va.add_argument("--project-id", default="default")

    vap = vsub.add_parser("analyze-project", help="Analyze all media references in a RAIN project")
    vap.add_argument("project", help="Path to project.json or project folder")

    vs = vsub.add_parser("scenes", help="Detect scenes in a video file")
    vs.add_argument("asset")

    vq = vsub.add_parser("quality", help="Measure deterministic visual quality of a video")
    vq.add_argument("asset")

    vsh = vsub.add_parser("shots", help="Analyze cinematography shot classifications")
    vsh.add_argument("asset")

    vsearch = vsub.add_parser("search", help="Search analyzed project footage")
    vsearch.add_argument("project_id")
    vsearch.add_argument("query")

    vref = vsub.add_parser("reference", help="Analyze editing style of a reference video")
    vref.add_argument("asset")

    vrep = vsub.add_parser("report", help="Show indexed intelligence reports for a project")
    vrep.add_argument("project_id")

    vsub.add_parser("jobs", help="List recent analysis jobs")

    vcache = vsub.add_parser("cache", help="Inspect vision frame/scene cache")
    vcsub = vcache.add_subparsers(dest="vcache_cmd", required=True)
    vcsub.add_parser("status", help="Show vision cache file count and size")


def handle_vision_command(args: argparse.Namespace, settings: RainSettings) -> int:
    """Dispatch `rain vision ...` subcommands."""
    index = FootageKnowledgeIndex(settings.workspace_root / ".rain" / "footage_index.db")
    vision_cache = settings.cache_dir / "vision"

    if args.vision_cmd == "doctor":
        pkgs = {p: importlib.util.find_spec(m) is not None for p, m in [("opencv", "cv2"), ("scenedetect", "scenedetect"), ("imagehash", "imagehash"), ("pillow", "PIL")]}
        payload = {
            "dependencies": pkgs,
            "external_media_upload_allowed": settings.allow_external_media_upload,
            "capabilities": {
                "frame_extraction": "VERIFIED" if pkgs["opencv"] and pkgs["imagehash"] else "MISSING_DEPENDENCY",
                "scene_detection": "VERIFIED" if pkgs["scenedetect"] else "MISSING_DEPENDENCY",
                "visual_quality_and_motion": "VERIFIED" if pkgs["opencv"] else "MISSING_DEPENDENCY",
                "audio_signal_analysis": "VERIFIED",
                "ocr_and_object_detection": "UNVERIFIED (optional models not installed)",
                "cloud_multimodal_vision": "BLOCKED" if not settings.allow_external_media_upload else "AVAILABLE",
            },
        }
        print(json.dumps(payload, indent=2))
        return 0

    if args.vision_cmd == "analyze":
        p = Path(args.asset).resolve()
        rep = analyze_media_asset(
            p,
            asset_id=p.stem,
            project_id=args.project_id,
            cache_dir=vision_cache,
            index=index,
            settings=settings,
        )
        print(rep.model_dump_json(indent=2))
        return 0

    if args.vision_cmd == "analyze-project":
        proj = load_project(args.project)
        engine = AnalysisJobEngine(settings.workspace_root)
        items = [(m.asset_id, Path(m.file_path)) for m in proj.media_references]
        job = engine.run_batch(
            project_id=proj.id,
            asset_items=items,
            worker_fn=lambda aid, path: analyze_media_asset(
                path, asset_id=aid, project_id=proj.id, cache_dir=vision_cache, index=index, settings=settings
            ),
        )
        print(job.model_dump_json(indent=2))
        return 0 if job.status.value in {"completed", "partial"} else 1

    if args.vision_cmd == "scenes":
        insp = inspect_media_file(args.asset)
        scenes = detect_scenes(args.asset, vision_cache / "scenes", asset_id=Path(args.asset).stem, duration_seconds=insp.duration_seconds or 1.0)
        print(json.dumps([s.model_dump(mode="json") for s in scenes], indent=2))
        return 0

    if args.vision_cmd in {"quality", "shots"}:
        p = Path(args.asset).resolve()
        rep = analyze_media_asset(p, asset_id=p.stem, project_id="cli_adhoc", cache_dir=vision_cache, settings=settings)
        if args.vision_cmd == "quality":
            print(rep.quality_summary.model_dump_json(indent=2) if rep.quality_summary else "{}")
        else:
            print(json.dumps([s.shot.model_dump(mode="json") for s in rep.scenes if s.shot], indent=2))
        return 0

    if args.vision_cmd == "search":
        hits = index.search(FootageSearchQuery(project_id=args.project_id, query_text=args.query))
        print(json.dumps([h.model_dump(mode="json") for h in hits], indent=2))
        return 0

    if args.vision_cmd == "reference":
        ref_rep = analyze_reference_video(args.asset, vision_cache / "ref", asset_id=Path(args.asset).stem)
        print(ref_rep.model_dump_json(indent=2))
        return 0

    if args.vision_cmd == "report":
        reps = index.list_project_reports(args.project_id)
        print(json.dumps([r.model_dump(mode="json") for r in reps], indent=2))
        return 0

    if args.vision_cmd == "cache" and args.vcache_cmd == "status":
        files = [f for f in vision_cache.rglob("*") if f.is_file()] if vision_cache.is_dir() else []
        print(json.dumps({"cache_dir": str(vision_cache), "file_count": len(files), "total_bytes": sum(f.stat().st_size for f in files)}, indent=2))
        return 0

    return 1
