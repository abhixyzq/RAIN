"""CLI subcommands for `rain ai ...` (Phase 03)."""

from __future__ import annotations

import argparse
import json

from rain.ai.benchmark import run_model_benchmark
from rain.ai.huggingface import HuggingFaceClient
from rain.ai.memory import ProjectMemoryStore
from rain.ai.model_hub import ModelHub, ModelRecord
from rain.ai.providers.base import ChatMessage, InferenceRequest, ProviderRegistry
from rain.ai.providers.free_cloud import OptionalFreeCloudProvider
from rain.ai.providers.ollama import OllamaProvider
from rain.ai.resource_manager import AIResourceManager
from rain.ai.router import ModelRouter, RoutingPolicy, RoutingTask
from rain.ai.skills import SkillRegistry
from rain.ai.tools import build_default_tool_registry
from rain.core.config import RainSettings


def register_ai_subcommands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Attach `rain ai ...` subcommands to the root parser."""
    ai_parser = subparsers.add_parser("ai", help="AI intelligence, model hub, routing, tools, skills, and memory")
    ai_sub = ai_parser.add_subparsers(dest="ai_cmd", required=True)

    ai_sub.add_parser("doctor", help="Inspect AI providers, memory budget, models, tools, and skills")
    ai_sub.add_parser("providers", help="List inference providers and health status")

    # models
    models_p = ai_sub.add_parser("models", help="Manage RAIN Model Hub")
    models_sub = models_p.add_subparsers(dest="models_cmd", required=True)
    models_sub.add_parser("list", help="List registered models")
    m_insp = models_sub.add_parser("inspect", help="Inspect a registered model")
    m_insp.add_argument("model_id")
    models_sub.add_parser("discover", help="Discover local model files and Ollama models")

    m_plan = models_sub.add_parser("plan-download", help="Plan a Hugging Face model download")
    m_plan.add_argument("repo_id")
    m_plan.add_argument("filename")
    m_plan.add_argument("--size-bytes", type=int, default=0)

    m_dl = models_sub.add_parser("download", help="Download an approved Hugging Face model file")
    m_dl.add_argument("repo_id")
    m_dl.add_argument("filename")
    m_dl.add_argument("--approve", action="store_true", help="Explicitly approve model download")

    # route, benchmark, generate, chat
    r_p = ai_sub.add_parser("route", help="Route a task to the best compatible free model")
    r_p.add_argument("task", help="Task type (e.g. creative_planning, media_inventory)")
    r_p.add_argument("--policy", choices=[p.value for p in RoutingPolicy], default=RoutingPolicy.RESOURCE_AWARE.value)
    r_p.add_argument("--lang", default="en", help="Required language code (e.g. en, hi)")

    b_p = ai_sub.add_parser("benchmark", help="Run reproducible benchmark against an installed model")
    b_p.add_argument("model_id")

    g_p = ai_sub.add_parser("generate", help="Run single-turn text generation")
    g_p.add_argument("--model", required=True)
    g_p.add_argument("--prompt", required=True)

    c_p = ai_sub.add_parser("chat", help="Run single-turn chat completion")
    c_p.add_argument("--model", required=True)
    c_p.add_argument("--message", required=True)

    # tools
    tools_p = ai_sub.add_parser("tools", help="Inspect registered AI tools")
    tools_sub = tools_p.add_subparsers(dest="tools_cmd", required=True)
    tools_sub.add_parser("list", help="List registered tools")

    # skills
    skills_p = ai_sub.add_parser("skills", help="Inspect and validate declarative skills")
    skills_sub = skills_p.add_subparsers(dest="skills_cmd", required=True)
    skills_sub.add_parser("list", help="List skills")
    skills_sub.add_parser("validate", help="Validate all skills against registered tools")

    # memory
    mem_p = ai_sub.add_parser("memory", help="Manage project-isolated AI memory")
    mem_sub = mem_p.add_subparsers(dest="memory_cmd", required=True)
    mem_l = mem_sub.add_parser("list", help="List memory entries for a project")
    mem_l.add_argument("project_id")
    mem_e = mem_sub.add_parser("export", help="Export memory entries for a project")
    mem_e.add_argument("project_id")
    mem_d = mem_sub.add_parser("delete", help="Delete all memory entries for a project")
    mem_d.add_argument("project_id")
    mem_d.add_argument("--approve", action="store_true", help="Confirm deletion")


def _default_provider_registry() -> ProviderRegistry:
    reg = ProviderRegistry()
    reg.register(OllamaProvider())
    reg.register(OptionalFreeCloudProvider())
    return reg


def handle_ai_command(args: argparse.Namespace, settings: RainSettings) -> int:
    """Dispatch `rain ai ...` subcommands."""
    hub = ModelHub(settings.workspace_root / ".rain" / "model_hub.db")
    mem = ProjectMemoryStore(settings.workspace_root / ".rain" / "memory.db")
    prov_reg = _default_provider_registry()
    tool_reg = build_default_tool_registry([settings.workspace_root])
    skill_reg = SkillRegistry()
    res_mgr = AIResourceManager(settings.workspace_root)

    if args.ai_cmd == "providers":
        out = [
            {
                "health": h.model_dump(mode="json"),
                "capabilities": prov_reg.get(h.provider_id).capabilities().model_dump(mode="json"),
            }
            for h in prov_reg.discover_health()
        ]
        print(json.dumps(out, indent=2))
        return 0

    if args.ai_cmd == "doctor":
        budget = res_mgr.measure_budget()
        health = prov_reg.discover_health()
        models = hub.list_models()
        skill_vals = skill_reg.validate_all(tool_reg)
        payload = {
            "resource_budget": budget.model_dump(mode="json"),
            "providers": [h.model_dump(mode="json") for h in health],
            "registered_models": len(models),
            "tools_count": len(tool_reg.list_tools()),
            "skills_valid": all(v.valid for v in skill_vals),
            "ai_inference_status": (
                "AVAILABLE" if any(h.available and h.installed_models for h in health) else "BLOCKED (no local runtime/model installed)"
            ),
        }
        print(json.dumps(payload, indent=2))
        return 0

    if args.ai_cmd == "models":
        if args.models_cmd == "list":
            print(json.dumps([m.model_dump(mode="json") for m in hub.list_models()], indent=2))
            return 0
        if args.models_cmd == "inspect":
            m = hub.get_model(args.model_id)
            if not m:
                print(json.dumps({"error": f"Model '{args.model_id}' not found."}))
                return 1
            print(m.model_dump_json(indent=2))
            return 0
        if args.models_cmd == "discover":
            local_found = hub.discover_local_models(settings.models_dir)
            ollama_h = prov_reg.get("ollama").health_check()
            for name in ollama_h.installed_models:
                hub.register_model(
                    ModelRecord(
                        model_id=f"ollama/{name}",
                        name=name,
                        provider="ollama",
                        file_format="ollama_blob",
                        installation_status="installed",
                    )
                )
            print(
                json.dumps(
                    {
                        "local_files_discovered": len(local_found),
                        "ollama_models_discovered": len(ollama_h.installed_models),
                        "ollama_available": ollama_h.available,
                    },
                    indent=2,
                )
            )
            return 0
        if args.models_cmd == "plan-download":
            hf = HuggingFaceClient(allow_network=settings.allow_external_services)
            plan = hf.plan_download(
                args.repo_id,
                args.filename,
                settings.models_dir,
                estimated_size_bytes=args.size_bytes,
            )
            print(plan.model_dump_json(indent=2))
            return 0
        if args.models_cmd == "download":
            hf = HuggingFaceClient(allow_network=settings.allow_external_services)
            plan = hf.plan_download(args.repo_id, args.filename, settings.models_dir)
            saved = hf.download_model(plan, approved=args.approve)
            print(json.dumps({"downloaded": str(saved)}, indent=2))
            return 0

    if args.ai_cmd == "route":
        router = ModelRouter(res_mgr, prov_reg)
        decision = router.route(
            RoutingTask(task_type=args.task, required_languages=[args.lang]),
            hub.list_models(),
            policy=RoutingPolicy(args.policy),
        )
        print(decision.model_dump_json(indent=2))
        return 0 if not decision.blocked else 1

    if args.ai_cmd == "benchmark":
        rep = run_model_benchmark(prov_reg.get("ollama"), args.model_id)
        print(rep.model_dump_json(indent=2))
        return 0 if rep.measurement_status == "measured" else 1

    if args.ai_cmd == "generate":
        ollama = prov_reg.get("ollama")
        resp = ollama.generate(InferenceRequest(model_id=args.model, prompt=args.prompt))
        print(resp.model_dump_json(indent=2))
        return 0

    if args.ai_cmd == "chat":
        ollama = prov_reg.get("ollama")
        resp = ollama.generate(
            InferenceRequest(model_id=args.model, messages=[ChatMessage(role="user", content=args.message)])
        )
        print(resp.model_dump_json(indent=2))
        return 0

    if args.ai_cmd == "tools" and args.tools_cmd == "list":
        print(json.dumps([t.model_dump(mode="json") for t in tool_reg.list_tools()], indent=2))
        return 0

    if args.ai_cmd == "skills":
        if args.skills_cmd == "list":
            print(json.dumps([s.model_dump(mode="json") for s in skill_reg.list_skills()], indent=2))
            return 0
        if args.skills_cmd == "validate":
            vals = skill_reg.validate_all(tool_reg)
            print(json.dumps([v.model_dump(mode="json") for v in vals], indent=2))
            return 0 if all(v.valid for v in vals) else 1

    if args.ai_cmd == "memory":
        if args.memory_cmd == "list":
            print(json.dumps([e.model_dump(mode="json") for e in mem.list_for_project(args.project_id)], indent=2))
            return 0
        if args.memory_cmd == "export":
            print(mem.export_project_memory(args.project_id))
            return 0
        if args.memory_cmd == "delete":
            if not args.approve:
                print(json.dumps({"error": "Pass --approve to confirm project memory deletion."}))
                return 1
            count = mem.delete_project_memory(args.project_id)
            print(json.dumps({"deleted_count": count, "project_id": args.project_id}, indent=2))
            return 0

    return 1
