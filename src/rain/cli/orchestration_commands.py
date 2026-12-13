"""CLI commands for `rain agent`, `rain workflow`, and `rain produce` (Phase 11)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rain.core.config import RainSettings
from rain.orchestration.agent_registry import AgentRegistry
from rain.orchestration.checkpoint_manager import CheckpointManager
from rain.orchestration.schemas import ProductionConstraints, ProductionObjective, ProductionRequest
from rain.orchestration.supervisor import RainSupervisor


def register_orchestration_subcommands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    pa = subparsers.add_parser("agent", help="Logical agent roles and permissions")
    asub = pa.add_subparsers(dest="agent_cmd", required=True)
    asub.add_parser("doctor", help="Inspect orchestration & agent capabilities")
    asub.add_parser("list", help="List logical agent roles and permissions")

    pw = subparsers.add_parser("workflow", help="Stateful workflow inspection and resume")
    wsub = pw.add_subparsers(dest="wf_cmd", required=True)
    wi = wsub.add_parser("inspect", help="Inspect a workflow checkpoint/manifest")
    wi.add_argument("workflow_id", help="Workflow ID")

    pp = subparsers.add_parser("produce", help="Run end-to-end AI-directed autonomous production")
    pp.add_argument("--project", required=True, help="Project ID")
    pp.add_argument("--prompt", required=True, help="Production creative instruction")
    pp.add_argument("--source", action="append", default=[], help="Source video path (repeatable)")
    pp.add_argument("--out-dir", required=True, help="Output project directory")
    pp.add_argument("--duration", type=float, default=26.0)
    pp.add_argument("--dry-run", action="store_true", help="Build and validate DAG without executing")


def handle_orchestration_command(args: argparse.Namespace, settings: RainSettings) -> int:
    reg = AgentRegistry()
    if args.command == "agent":
        if args.agent_cmd == "doctor":
            print(json.dumps({"roles_count": len(reg.list_roles()), "zero_cost_enforced": True, "external_upload": settings.allow_external_media_upload}, indent=2))
            return 0
        if args.agent_cmd == "list":
            print(json.dumps([r.model_dump() for r in reg.list_roles()], indent=2))
            return 0

    if args.command == "workflow" and args.wf_cmd == "inspect":
        cm = CheckpointManager(settings.cache_dir / "orchestration.db")
        cp = cm.load_checkpoint(args.workflow_id)
        mf = cm.load_manifest(args.workflow_id)
        print(json.dumps({"checkpoint": cp.model_dump() if cp else None, "manifest": mf.model_dump() if mf else None}, indent=2))
        return 0 if (cp or mf) else 1

    if args.command == "produce":
        sup = RainSupervisor(settings=settings)
        req = ProductionRequest(
            project_id=args.project,
            project_dir=args.out_dir,
            source_video_paths=args.source,
            objective=ProductionObjective(prompt=args.prompt, target_duration_seconds=args.duration),
            constraints=ProductionConstraints(),
        )
        if args.dry_run:
            wf = sup.build_workflow_graph(req)
            print(wf.model_dump_json(indent=2))
            return 0
        manifest = sup.execute_production(req)
        print(manifest.model_dump_json(indent=2))
        return 0 if manifest.state == "VERIFIED" else 1

    return 1
