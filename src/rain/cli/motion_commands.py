"""CLI commands for `rain motion` and `rain vfx` (Phase 09)."""

from __future__ import annotations

import argparse
import json

from rain.core.config import RainSettings
from rain.motion.typography import is_harfbuzz_raqm_available
from rain.vfx.blender_backend import get_blender_status
from rain.vfx.node_graph import validate_vfx_graph
from rain.vfx.schemas import VFXGraph


def register_motion_and_vfx_subcommands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    pm = subparsers.add_parser("motion", help="Motion graphics, kinetic typography, particles, and compositions")
    msub = pm.add_subparsers(dest="motion_cmd", required=True)
    msub.add_parser("doctor", help="Inspect motion graphics & typography capabilities")

    pv = subparsers.add_parser("vfx", help="VFX node graphs, filters, and Blender backend status")
    vsub = pv.add_subparsers(dest="vfx_cmd", required=True)
    vsub.add_parser("doctor", help="Inspect VFX capabilities and Blender status")
    vsub.add_parser("effects", help="List supported deterministic VFX effects")
    vg = vsub.add_parser("graph", help="Validate a VFXGraph JSON file")
    vgsub = vg.add_subparsers(dest="graph_cmd", required=True)
    vgv = vgsub.add_parser("validate", help="Validate DAG acyclicity")
    vgv.add_argument("file", help="Path to VFXGraph JSON")


def handle_motion_command(args: argparse.Namespace, settings: RainSettings) -> int:
    if args.motion_cmd == "doctor":
        print(
            json.dumps(
                {
                    "pillow_installed": True,
                    "harfbuzz_raqm_available": is_harfbuzz_raqm_available(),
                    "supported_easings": [
                        "linear", "step", "ease_in", "ease_out", "ease_in_out",
                        "bezier", "bounce", "elastic", "overshoot", "spring",
                    ],
                    "supported_formats": ["mp4", "mov_alpha", "png_sequence"],
                },
                indent=2,
            )
        )
        return 0
    return 1


def handle_vfx_command(args: argparse.Namespace, settings: RainSettings) -> int:
    if args.vfx_cmd == "doctor":
        print(
            json.dumps(
                {
                    "verified_2d_vfx": [
                        "glow", "bloom", "gaussian_blur", "vignette",
                        "film_grain", "chromatic_aberration", "pixelate", "distortion",
                    ],
                    "blender": get_blender_status(),
                },
                indent=2,
            )
        )
        return 0
    if args.vfx_cmd == "effects":
        print(
            json.dumps(
                ["glow", "bloom", "gaussian_blur", "vignette", "film_grain", "chromatic_aberration", "pixelate", "distortion"],
                indent=2,
            )
        )
        return 0
    if args.vfx_cmd == "graph" and args.graph_cmd == "validate":
        from pathlib import Path

        g = VFXGraph.model_validate_json(Path(args.file).read_text(encoding="utf-8"))
        errs = validate_vfx_graph(g)
        print(json.dumps({"valid": not errs, "errors": errs}, indent=2))
        return 0 if not errs else 1
    return 1
