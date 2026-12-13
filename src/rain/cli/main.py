"""RAIN Diagnostic, Media, Timeline, and Render CLI (Phase 01 + Phase 02)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from rain import __version__
from rain.cli.ai_commands import handle_ai_command, register_ai_subcommands
from rain.cli.audio_commands import handle_audio_command, handle_voice_command, register_audio_and_voice_subcommands
from rain.cli.director_commands import handle_director_command, register_director_subcommands
from rain.cli.motion_commands import handle_motion_command, handle_vfx_command, register_motion_and_vfx_subcommands
from rain.cli.orchestration_commands import handle_orchestration_command, register_orchestration_subcommands
from rain.cli.quality_commands import handle_quality_command, register_quality_subcommands
from rain.cli.edit_commands import handle_edit_command, register_edit_subcommands
from rain.cli.generate_commands import handle_generate_command, register_generate_subcommands
from rain.cli.vision_commands import handle_vision_command, register_vision_subcommands
from rain.cli.visual_commands import handle_visual_command, register_visual_subcommands
from rain.core.config import RainSettings, load_settings
from rain.core.logging import configure_logging, get_logger
from rain.media.proxy import ProxyProfile, create_proxy
from rain.media.scanner import inspect_media_file, scan_media_folder
from rain.media.thumbnails import extract_thumbnail, generate_contact_sheet
from rain.media.waveform import extract_waveform
from rain.render.ffmpeg_backend import FfmpegRenderBackend
from rain.system.capabilities import CapabilityReport, evaluate_capabilities
from rain.system.dependencies import DependencyReport, inspect_dependencies
from rain.system.hardware import HardwareSnapshot, detect_hardware
from rain.timeline.operations import validate_timeline
from rain.timeline.otio_adapter import export_otio_file
from rain.timeline.persistence import create_project, load_project


def build_doctor_payload(
    settings: RainSettings,
    hardware: HardwareSnapshot,
    dependencies: DependencyReport,
    capabilities: CapabilityReport,
) -> dict[str, Any]:
    """Assemble a serializable diagnostic payload."""
    return {
        "rain_version": __version__,
        "settings": settings.model_dump(mode="json"),
        "hardware": hardware.model_dump(mode="json"),
        "dependencies": dependencies.model_dump(mode="json"),
        "capabilities": capabilities.model_dump(mode="json"),
    }


def _format_doctor_text(
    settings: RainSettings,
    hardware: HardwareSnapshot,
    dependencies: DependencyReport,
    capabilities: CapabilityReport,
) -> str:
    lines: list[str] = [
        f"RAIN v{__version__} — System & Intelligence Diagnostic",
        "=" * 60,
        f"Environment      : {settings.env}",
        f"Workspace Root   : {settings.workspace_root}",
        f"Detected Profile : {capabilities.detected_profile.value}",
        f"Selected Profile : {capabilities.selected_profile.value}",
        f"External Cloud   : {'ENABLED' if settings.allow_external_services else 'DISABLED (local-first)'}",
        f"Auto Downloads   : {'ENABLED' if settings.allow_auto_model_download else 'DISABLED'}",
        "",
        "[Hardware]",
        f"  OS             : {hardware.os_name} {hardware.os_release} ({hardware.os_version})",
        f"  Python         : {hardware.python_version} (venv={hardware.in_virtualenv})",
        f"  CPU            : {hardware.cpu.model} ({hardware.cpu.architecture}, {hardware.cpu.logical_cores} logical cores)",
        f"  Memory         : {hardware.memory.total_gb} GB total / {hardware.memory.available_gb} GB free ({hardware.memory.used_percent}% used)",
        f"  Disk           : {hardware.disk.free_gb} GB free / {hardware.disk.total_gb} GB total",
    ]
    if hardware.gpus:
        for idx, gpu in enumerate(hardware.gpus, start=1):
            vram = f"{gpu.vram_gb} GB VRAM" if gpu.vram_gb is not None else "shared memory"
            kind = "integrated" if gpu.is_integrated else "discrete"
            lines.append(f"  GPU #{idx}         : {gpu.name} [{gpu.vendor}, {kind}, {vram}]")
    else:
        lines.append("  GPU            : None detected")

    if hardware.ffmpeg.available:
        lines.append(
            f"  FFmpeg         : {hardware.ffmpeg.version} | hwaccels={', '.join(hardware.ffmpeg.hwaccels)}"
        )
    else:
        lines.append("  FFmpeg         : NOT FOUND")

    lines.extend(["", f"[Dependencies] ({dependencies.available_count} available, {dependencies.missing_count} missing)"])
    for dep in dependencies.items:
        marker = "OK  " if dep.available else "MISS"
        ver = f" ({dep.version})" if dep.version else ""
        lines.append(f"  [{marker}] {dep.name:<18} [{dep.tier}] {dep.license}{ver}")

    lines.extend(["", "[Capabilities]"])
    for cap in capabilities.capabilities:
        lines.append(f"  - {cap.id:<28} : {cap.status.value.upper()} — {cap.reason}")

    return "\n".join(lines)


def run_doctor(as_json: bool = False, no_log_file: bool = False) -> int:
    """Execute the `rain doctor` diagnostic workflow."""
    settings = load_settings()
    configure_logging(settings, log_to_file=not no_log_file)
    logger = get_logger("cli.doctor")
    logger.info("Running RAIN system diagnostic.")

    hardware = detect_hardware(settings.workspace_root)
    dependencies = inspect_dependencies()
    capabilities = evaluate_capabilities(settings, hardware, dependencies)

    if as_json:
        payload = build_doctor_payload(settings, hardware, dependencies, capabilities)
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(_format_doctor_text(settings, hardware, dependencies, capabilities))

    logger.info(
        "Diagnostic completed: profile=%s, deps_available=%d, deps_missing=%d",
        capabilities.selected_profile.value,
        dependencies.available_count,
        dependencies.missing_count,
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Create the root argument parser for `rain`."""
    parser = argparse.ArgumentParser(
        prog="rain",
        description="RAIN — Rendering & Artificial Intelligence Network CLI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # doctor / version / config
    doctor_parser = subparsers.add_parser("doctor", help="Inspect hardware, dependencies, and capabilities")
    doctor_parser.add_argument("--json", action="store_true", help="Output diagnostic report as JSON")
    doctor_parser.add_argument("--no-log-file", action="store_true", help="Disable writing logs to disk")

    subparsers.add_parser("version", help="Show RAIN version")
    subparsers.add_parser("config", help="Print validated configuration as JSON")

    # media commands
    media_parser = subparsers.add_parser("media", help="Inspect, scan, and analyze local media")
    media_sub = media_parser.add_subparsers(dest="media_cmd", required=True)

    m_inspect = media_sub.add_parser("inspect", help="Inspect a single media file")
    m_inspect.add_argument("file", help="Path to local media file")

    m_scan = media_sub.add_parser("scan", help="Scan a folder for media files")
    m_scan.add_argument("folder", help="Path to local folder")
    m_scan.add_argument("--no-recursive", action="store_true", help="Only scan top-level directory")

    m_thumb = media_sub.add_parser("thumbnail", help="Extract thumbnail or contact sheet")
    m_thumb.add_argument("file", help="Path to local video/image file")
    m_thumb.add_argument("--time", type=float, default=None, help="Timestamp in seconds")
    m_thumb.add_argument("--sheet", action="store_true", help="Generate a 4x2 contact sheet")

    m_wave = media_sub.add_parser("waveform", help="Extract audio waveform and silence intervals")
    m_wave.add_argument("file", help="Path to local media file with audio")
    m_wave.add_argument("--buckets", type=int, default=120, help="Number of waveform buckets")

    # proxy commands
    proxy_parser = subparsers.add_parser("proxy", help="Manage preview proxy media")
    proxy_sub = proxy_parser.add_subparsers(dest="proxy_cmd", required=True)
    p_create = proxy_sub.add_parser("create", help="Create or reuse a cached proxy")
    p_create.add_argument("file", help="Path to source video file")
    p_create.add_argument("--profile", choices=["360p", "540p", "720p"], default="540p")

    # project commands
    proj_parser = subparsers.add_parser("project", help="Create and inspect RAIN projects")
    proj_sub = proj_parser.add_subparsers(dest="project_cmd", required=True)
    pr_create = proj_sub.add_parser("create", help="Create a new RAIN project")
    pr_create.add_argument("name", help="Project name")
    pr_info = proj_sub.add_parser("info", help="Show project summary")
    pr_info.add_argument("project", help="Path to project.json or project folder")

    # timeline commands
    tl_parser = subparsers.add_parser("timeline", help="Validate and export canonical timelines")
    tl_sub = tl_parser.add_subparsers(dest="timeline_cmd", required=True)
    tl_val = tl_sub.add_parser("validate", help="Validate project active timeline")
    tl_val.add_argument("project", help="Path to project.json or project folder")
    tl_exp = tl_sub.add_parser("export", help="Export project active timeline to OpenTimelineIO (.otio)")
    tl_exp.add_argument("project", help="Path to project.json or project folder")
    tl_exp.add_argument("--output", default=None, help="Output .otio path")

    # render command
    render_parser = subparsers.add_parser("render", help="Render a RAIN project active timeline")
    render_parser.add_argument("project", help="Path to project.json or project folder")
    render_parser.add_argument("--output", default=None, help="Output MP4 path")

    # ai commands (Phase 03)
    register_ai_subcommands(subparsers)
    # vision commands (Phase 04)
    register_vision_subcommands(subparsers)
    # director commands (Phase 05)
    register_director_subcommands(subparsers)
    # edit commands (Phase 06)
    register_edit_subcommands(subparsers)
    # visual commands (Phase 07)
    register_visual_subcommands(subparsers)
    # audio & voice commands (Phase 08)
    register_audio_and_voice_subcommands(subparsers)
    # motion & vfx commands (Phase 09)
    register_motion_and_vfx_subcommands(subparsers)
    # generate commands (Phase 10)
    register_generate_subcommands(subparsers)
    # orchestration commands (Phase 11)
    register_orchestration_subcommands(subparsers)
    # quality commands (Phase 12)
    register_quality_subcommands(subparsers)

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    settings = load_settings()

    if args.command == "version":
        print(f"RAIN v{__version__}")
        return 0
    if args.command == "config":
        print(json.dumps(settings.model_dump(mode="json"), indent=2, ensure_ascii=False))
        return 0
    if args.command == "doctor":
        return run_doctor(as_json=args.json, no_log_file=args.no_log_file)

    try:
        if args.command == "media":
            if args.media_cmd == "inspect":
                res = inspect_media_file(args.file)
                print(res.model_dump_json(indent=2))
                return 0 if res.status == "valid" else 1
            if args.media_cmd == "scan":
                items = scan_media_folder(args.folder, recursive=not args.no_recursive)
                print(json.dumps([i.model_dump(mode="json") for i in items], indent=2))
                return 0
            if args.media_cmd == "thumbnail":
                thumb_dir = settings.cache_dir / "thumbnails"
                if args.sheet:
                    res_t = generate_contact_sheet(args.file, thumb_dir)
                else:
                    res_t = extract_thumbnail(args.file, thumb_dir, timestamp_seconds=args.time)
                print(res_t.model_dump_json(indent=2))
                return 0
            if args.media_cmd == "waveform":
                wf = extract_waveform(args.file, bucket_count=args.buckets)
                print(wf.model_dump_json(indent=2))
                return 0

        if args.command == "proxy" and args.proxy_cmd == "create":
            res_p = create_proxy(
                args.file,
                settings.cache_dir / "proxies",
                profile=ProxyProfile(args.profile),
            )
            print(res_p.model_dump_json(indent=2))
            return 0

        if args.command == "project":
            if args.project_cmd == "create":
                proj, proj_file = create_project(args.name, settings.projects_dir)
                print(json.dumps({"project_id": proj.id, "project_file": str(proj_file)}, indent=2))
                return 0
            if args.project_cmd == "info":
                proj = load_project(args.project)
                tl = proj.get_active_timeline()
                summary = {
                    "id": proj.id,
                    "name": proj.name,
                    "schema_version": proj.schema_version,
                    "project_version": proj.project_version,
                    "media_count": len(proj.media_references),
                    "active_timeline": tl.name,
                    "duration_seconds": round(tl.duration.to_seconds(), 3),
                    "tracks": len(tl.tracks),
                }
                print(json.dumps(summary, indent=2))
                return 0

        if args.command == "timeline":
            proj = load_project(args.project)
            tl = proj.get_active_timeline()
            if args.timeline_cmd == "validate":
                errs = validate_timeline(tl)
                print(json.dumps({"valid": not errs, "errors": errs}, indent=2))
                return 0 if not errs else 1
            if args.timeline_cmd == "export":
                proj_path = Path(args.project).resolve()
                base_dir = proj_path if proj_path.is_dir() else proj_path.parent
                out_otio = Path(args.output) if args.output else (base_dir / f"{tl.name.lower().replace(' ', '_')}.otio")
                rep = export_otio_file(tl, out_otio)
                print(json.dumps({"output": str(out_otio.resolve()), "report": rep.model_dump(mode="json")}, indent=2))
                return 0

        if args.command == "ai":
            return handle_ai_command(args, settings)
        if args.command == "vision":
            return handle_vision_command(args, settings)
        if args.command == "director":
            return handle_director_command(args, settings)
        if args.command == "edit":
            return handle_edit_command(args, settings)
        if args.command == "visual":
            return handle_visual_command(args, settings)
        if args.command == "audio":
            return handle_audio_command(args, settings)
        if args.command == "voice":
            return handle_voice_command(args, settings)
        if args.command == "motion":
            return handle_motion_command(args, settings)
        if args.command == "vfx":
            return handle_vfx_command(args, settings)
        if args.command == "generate":
            return handle_generate_command(args, settings)
        if args.command in {"agent", "workflow", "produce"}:
            return handle_orchestration_command(args, settings)
        if args.command == "quality":
            return handle_quality_command(args, settings)

        if args.command == "render":
            proj = load_project(args.project)
            proj_path = Path(args.project).resolve()
            base_dir = proj_path if proj_path.is_dir() else proj_path.parent
            out_mp4 = Path(args.output) if args.output else (base_dir / "renders" / "output.mp4")
            backend = FfmpegRenderBackend()
            res_r = backend.render(proj, out_mp4)
            print(res_r.model_dump_json(indent=2))
            return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
