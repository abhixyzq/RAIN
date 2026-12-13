"""CLI subcommands for `rain edit ...` (Phase 06)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rain.core.config import RainSettings
from rain.director.revision_engine import apply_prompt_revision
from rain.edit.color_grading import prompt_to_color_grade
from rain.edit.color_matching import compute_color_match
from rain.edit.color_scopes import compute_color_scopes
from rain.edit.compositing import ASPECT_PRESETS
from rain.edit.effects import build_default_effect_registry
from rain.edit.stabilization import stabilize_video
from rain.edit.transitions import list_supported_transitions
from rain.render.ffmpeg_backend import FfmpegRenderBackend
from rain.timeline.models import Effect
from rain.timeline.operations import TimelineEditor
from rain.timeline.persistence import load_project, save_project
from rain.vision.frame_extractor import extract_adaptive_frames


def register_edit_subcommands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Attach `rain edit ...` subcommands to the root parser."""
    ep = subparsers.add_parser("edit", help="Professional effects, transitions, color, scopes, stabilization, and revisions")
    esub = ep.add_subparsers(dest="edit_cmd", required=True)

    esub.add_parser("doctor", help="Inspect Phase 06 effects, transitions, and color capabilities")

    eff_p = esub.add_parser("effects", help="List or inspect executable effects")
    eff_sub = eff_p.add_subparsers(dest="eff_cmd", required=True)
    eff_sub.add_parser("list", help="List all registered effects")
    eff_i = eff_sub.add_parser("inspect", help="Inspect effect parameters")
    eff_i.add_argument("effect_id")

    tr_p = esub.add_parser("transitions", help="List supported executable transitions")
    tr_sub = tr_p.add_subparsers(dest="tr_cmd", required=True)
    tr_sub.add_parser("list", help="List supported FFmpeg xfade transitions")

    col_p = esub.add_parser("color", help="Color analysis, grading, and matching")
    col_sub = col_p.add_subparsers(dest="col_cmd", required=True)
    col_g = col_sub.add_parser("grade", help="Apply prompt-driven color grade to a project")
    col_g.add_argument("project")
    col_g.add_argument("--direction", required=True)
    col_g.add_argument("--dry-run", action="store_true")
    col_m = col_sub.add_parser("match", help="Compute color match between two frames")
    col_m.add_argument("source_frame")
    col_m.add_argument("reference_frame")

    sc_p = esub.add_parser("scopes", help="Compute machine-readable color scopes for an image/video")
    sc_p.add_argument("asset")

    st_p = esub.add_parser("stabilize", help="Run 2-pass VidStab stabilization on a video")
    st_p.add_argument("asset")
    st_p.add_argument("--output", required=True)

    ref_p = esub.add_parser("reframe", help="Change project aspect ratio (16:9, 9:16, 1:1, 21:9, 4:5)")
    ref_p.add_argument("project")
    ref_p.add_argument("--aspect", choices=list(ASPECT_PRESETS.keys()), required=True)

    rev_p = esub.add_parser("revise", help="Apply prompt-based professional effect/timeline revision")
    rev_p.add_argument("project")
    rev_p.add_argument("--prompt", required=True)
    rev_p.add_argument("--dry-run", action="store_true")

    prev_p = esub.add_parser("preview", help="Render a 720p preview of a project")
    prev_p.add_argument("project")
    prev_p.add_argument("--output", default=None)


def handle_edit_command(args: argparse.Namespace, settings: RainSettings) -> int:
    """Dispatch `rain edit ...` subcommands."""
    reg = build_default_effect_registry()

    if args.edit_cmd == "doctor":
        print(
            json.dumps(
                {
                    "effects_count": len(reg.list_effects()),
                    "transitions_count": len(list_supported_transitions()),
                    "aspect_presets": list(ASPECT_PRESETS.keys()),
                },
                indent=2,
            )
        )
        return 0

    if args.edit_cmd == "effects":
        if args.eff_cmd == "list":
            print(json.dumps([e.model_dump(mode="json") for e in reg.list_effects()], indent=2))
            return 0
        if args.eff_cmd == "inspect":
            d = reg.get(args.effect_id)
            if not d:
                print(json.dumps({"error": f"Effect '{args.effect_id}' not found."}))
                return 1
            print(d.model_dump_json(indent=2))
            return 0

    if args.edit_cmd == "transitions" and args.tr_cmd == "list":
        print(json.dumps([t.model_dump(mode="json") for t in list_supported_transitions()], indent=2))
        return 0

    if args.edit_cmd == "color":
        if args.col_cmd == "match":
            res = compute_color_match(args.source_frame, args.reference_frame)
            print(res.model_dump_json(indent=2))
            return 0
        if args.col_cmd == "grade":
            proj_path = Path(args.project).resolve()
            proj_file = proj_path / "project.json" if proj_path.is_dir() else proj_path
            proj = load_project(proj_file)
            gp = prompt_to_color_grade(args.direction)
            if not args.dry_run:
                tl = proj.get_active_timeline()
                for t in tl.tracks:
                    if t.kind == "video" and not t.locked:
                        for c in t.clips:
                            c.effects.append(Effect(effect_type="color_grade", parameters=gp.model_dump(), order=len(c.effects)))
                save_project(proj, proj_file)
            print(json.dumps({"dry_run": args.dry_run, "grade": gp.model_dump(mode="json")}, indent=2))
            return 0

    if args.edit_cmd == "scopes":
        p = Path(args.asset).resolve()
        if p.suffix.lower() in {".mp4", ".mov", ".mkv", ".avi"}:
            frames = extract_adaptive_frames(p, settings.cache_dir / "scopes", asset_id=p.stem, max_frames=1)
            target_img = frames[0].frame_path
        else:
            target_img = str(p)
        print(compute_color_scopes(target_img).model_dump_json(indent=2))
        return 0

    if args.edit_cmd == "stabilize":
        res = stabilize_video(args.asset, args.output, settings.cache_dir / "vidstab")
        print(res.model_dump_json(indent=2))
        return 0

    if args.edit_cmd == "reframe":
        proj_path = Path(args.project).resolve()
        proj_file = proj_path / "project.json" if proj_path.is_dir() else proj_path
        proj = load_project(proj_file)
        w, h = ASPECT_PRESETS[args.aspect]
        tl = proj.get_active_timeline()
        tl.width, tl.height = w, h
        proj.output_settings.width, proj.output_settings.height = w, h
        save_project(proj, proj_file)
        print(json.dumps({"aspect": args.aspect, "width": w, "height": h}, indent=2))
        return 0

    if args.edit_cmd == "revise":
        proj_path = Path(args.project).resolve()
        proj_file = proj_path / "project.json" if proj_path.is_dir() else proj_path
        proj = load_project(proj_file)
        editor = TimelineEditor(proj)
        res = apply_prompt_revision(editor, args.prompt)
        if not args.dry_run:
            save_project(editor.project, proj_file)
        print(res.model_dump_json(indent=2))
        return 0

    if args.edit_cmd == "preview":
        proj_path = Path(args.project).resolve()
        proj_file = proj_path / "project.json" if proj_path.is_dir() else proj_path
        proj = load_project(proj_file)
        proj.output_settings.width, proj.output_settings.height = 1280, 720
        out_mp4 = Path(args.output) if args.output else (proj_file.parent / "renders" / "preview_720p.mp4")
        r_res = FfmpegRenderBackend().render(proj, out_mp4)
        print(r_res.model_dump_json(indent=2))
        return 0

    return 1
