"""CLI commands for `rain visual` (Phase 07 Visual Intelligence & Tracking)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rain.core.config import RainSettings
from rain.visual.depth_engine import get_depth_capability_status
from rain.visual.detector import detect_objects_in_video
from rain.visual.detector_registry import VisualModelRegistry
from rain.visual.multi_object_tracker import track_objects_in_video
from rain.visual.ocr_engine import get_ocr_status
from rain.visual.point_tracker import track_points_lk
from rain.visual.visual_cache import VisualCache


def register_visual_subcommands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = subparsers.add_parser("visual", help="Visual intelligence, tracking, segmentation, and CV diagnostics")
    sub = p.add_subparsers(dest="visual_cmd", required=True)

    sub.add_parser("doctor", help="Inspect verified vs blocked computer vision capabilities")

    m = sub.add_parser("models", help="Visual model registry commands")
    msub = m.add_subparsers(dest="models_cmd", required=True)
    msub.add_parser("list", help="List registered visual models and verification status")

    d = sub.add_parser("detect", help="Run classical object detection on a video")
    d.add_argument("asset", help="Path to local video file")
    d.add_argument("--query", default=None, help="Optional color/object query hint")
    d.add_argument("--stride", type=int, default=5, help="Sample stride in frames")

    t = sub.add_parser("track", help="Run multi-object tracking on a video")
    t.add_argument("asset", help="Path to local video file")
    t.add_argument("--query", default=None, help="Optional color/object query hint")

    pts = sub.add_parser("points", help="Run Lucas-Kanade optical flow point tracking")
    pts.add_argument("asset", help="Path to local video file")

    c = sub.add_parser("cache", help="Visual cache status")
    csub = c.add_subparsers(dest="cache_cmd", required=True)
    csub.add_parser("status", help="Show SQLite visual cache entry count and size")


def handle_visual_command(args: argparse.Namespace, settings: RainSettings) -> int:
    reg = VisualModelRegistry(models_root=settings.workspace_root / "models" / "visual")

    if args.visual_cmd == "doctor":
        models = reg.list_models()
        payload = {
            "verified_backends": [m.model_id for m in models if m.status == "VERIFIED"],
            "blocked_or_unverified_models": [
                {"model_id": m.model_id, "status": m.status, "reason": m.status_reason}
                for m in models
                if m.status != "VERIFIED"
            ],
            "depth_status": get_depth_capability_status(),
            "ocr_status": get_ocr_status(),
        }
        print(json.dumps(payload, indent=2))
        return 0

    if args.visual_cmd == "models" and args.models_cmd == "list":
        print(json.dumps([m.model_dump() for m in reg.list_models()], indent=2))
        return 0

    if args.visual_cmd == "detect":
        dets = detect_objects_in_video(args.asset, asset_id=Path(args.asset).stem, query=args.query, sample_stride=args.stride)
        print(json.dumps({"detections_count": len(dets), "sample": [d.model_dump() for d in dets[:10]]}, indent=2))
        return 0

    if args.visual_cmd == "track":
        tracks = track_objects_in_video(args.asset, asset_id=Path(args.asset).stem, query=args.query)
        print(json.dumps({"tracks_count": len(tracks), "tracks": [t.model_dump() for t in tracks[:5]]}, indent=2))
        return 0

    if args.visual_cmd == "points":
        points = track_points_lk(args.asset, asset_id=Path(args.asset).stem)
        print(json.dumps({"points_count": len(points), "points": [p.model_dump() for p in points[:5]]}, indent=2))
        return 0

    if args.visual_cmd == "cache" and args.cache_cmd == "status":
        cache = VisualCache(settings.cache_dir / "visual_cache.db")
        print(json.dumps(cache.status(), indent=2))
        return 0

    return 1
