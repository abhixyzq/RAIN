"""RAIN Diagnostic & Control CLI (Phase 01)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from rain import __version__
from rain.core.config import RainSettings, load_settings
from rain.core.logging import configure_logging, get_logger
from rain.system.capabilities import CapabilityReport, evaluate_capabilities
from rain.system.dependencies import DependencyReport, inspect_dependencies
from rain.system.hardware import HardwareSnapshot, detect_hardware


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

    doctor_parser = subparsers.add_parser("doctor", help="Inspect hardware, dependencies, and capabilities")
    doctor_parser.add_argument("--json", action="store_true", help="Output diagnostic report as JSON")
    doctor_parser.add_argument("--no-log-file", action="store_true", help="Disable writing logs to disk")

    subparsers.add_parser("version", help="Show RAIN version")
    subparsers.add_parser("config", help="Print validated configuration as JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "version":
        print(f"RAIN v{__version__}")
        return 0
    if args.command == "config":
        settings = load_settings()
        print(json.dumps(settings.model_dump(mode="json"), indent=2, ensure_ascii=False))
        return 0
    if args.command == "doctor":
        return run_doctor(as_json=args.json, no_log_file=args.no_log_file)
    return 1


if __name__ == "__main__":
    sys.exit(main())
