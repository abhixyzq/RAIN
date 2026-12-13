"""CLI commands for `rain generate` (Phase 10 Generative & Procedural Production)."""

from __future__ import annotations

import argparse
import json

from rain.core.config import RainSettings
from rain.generate.comfyui_adapter import get_comfyui_status
from rain.generate.generation_jobs import GenerationCache
from rain.generate.procedural_provider import execute_generation_request
from rain.generate.prompt_compiler import compile_generation_prompt
from rain.generate.provider_registry import GenerationProviderRegistry


def register_generate_subcommands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    pg = subparsers.add_parser("generate", help="Generative AI registry, zero-cost firewall, and procedural assets")
    gsub = pg.add_subparsers(dest="gen_cmd", required=True)
    gsub.add_parser("doctor", help="Inspect verified procedural vs blocked neural generation capabilities")
    gsub.add_parser("providers", help="List all registered generation providers and statuses")

    pr = gsub.add_parser("procedural", help="Generate a procedural studio background image or video")
    pr.add_argument("--prompt", required=True, help="Creative background description")
    pr.add_argument("--output", required=True, help="Output image (.png) or video (.mp4) path")
    pr.add_argument("--modality", default="BACKGROUND_GENERATION", choices=["BACKGROUND_GENERATION", "TEXT_TO_VIDEO"])
    pr.add_argument("--duration", type=float, default=5.0)

    gc = gsub.add_parser("cache", help="Generation cache status")
    gcsub = gc.add_subparsers(dest="gcache_cmd", required=True)
    gcsub.add_parser("status", help="Show generation cache entry count")


def handle_generate_command(args: argparse.Namespace, settings: RainSettings) -> int:
    reg = GenerationProviderRegistry(models_root=settings.workspace_root / "models" / "generate")
    if args.gen_cmd == "doctor":
        provs = reg.list_providers()
        print(
            json.dumps(
                {
                    "verified_providers": [p.provider_id for p in provs if p.status == "VERIFIED"],
                    "blocked_or_unsupported": [
                        {"provider_id": p.provider_id, "status": p.status, "reason": p.status_reason}
                        for p in provs
                        if p.status != "VERIFIED"
                    ],
                    "comfyui": get_comfyui_status(),
                    "external_media_upload_allowed": settings.allow_external_media_upload,
                },
                indent=2,
            )
        )
        return 0
    if args.gen_cmd == "providers":
        print(json.dumps([p.model_dump() for p in reg.list_providers()], indent=2))
        return 0
    if args.gen_cmd == "procedural":
        req = compile_generation_prompt(
            args.prompt,
            project_id="cli",
            modality=args.modality,
            duration_seconds=args.duration,
        )
        res = execute_generation_request(req, args.output)
        print(res.model_dump_json(indent=2))
        return 0 if res.status == "COMPLETED" else 1
    if args.gen_cmd == "cache" and args.gcache_cmd == "status":
        cache = GenerationCache(settings.cache_dir / "generation_cache.db")
        print(json.dumps(cache.status(), indent=2))
        return 0
    return 1
