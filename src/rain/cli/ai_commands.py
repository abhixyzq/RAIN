"""CLI subcommands for `rain ai ...` (Phase 03 + Phase 03.2 Cloud Gateway)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rain.ai.benchmark import run_model_benchmark
from rain.ai.gateway import RainCloudGateway
from rain.ai.huggingface import HuggingFaceClient
from rain.ai.memory import ProjectMemoryStore
from rain.ai.model_hub import ModelHub
from rain.ai.providers.base import ChatMessage, InferenceRequest
from rain.ai.resource_manager import AIResourceManager
from rain.ai.router import ModelRouter, RoutingPolicy, RoutingTask
from rain.ai.skills import SkillRegistry
from rain.ai.tools import build_default_tool_registry
from rain.core.config import RainSettings, get_credential_presence


def register_ai_subcommands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Attach `rain ai ...` subcommands to the root parser."""
    ai_parser = subparsers.add_parser("ai", help="AI intelligence, cloud gateway, model hub, routing, and tools")
    ai_sub = ai_parser.add_subparsers(dest="ai_cmd", required=True)

    ai_sub.add_parser("doctor", help="Inspect AI providers, credentials (boolean), firewall, and resource budget")

    prov_p = ai_sub.add_parser("providers", help="List inference providers or check health")
    prov_sub = prov_p.add_subparsers(dest="prov_cmd", required=False)
    prov_sub.add_parser("health", help="Run non-inference health & model discovery on configured providers")

    # models
    models_p = ai_sub.add_parser("models", help="Manage RAIN Model Hub")
    models_sub = models_p.add_subparsers(dest="models_cmd", required=True)
    m_list = models_sub.add_parser("list", help="List registered models")
    m_list.add_argument("--free", action="store_true", help="Show only verified free-tier / zero-cost models")
    m_insp = models_sub.add_parser("inspect", help="Inspect a registered model")
    m_insp.add_argument("model_id")
    models_sub.add_parser("discover", help="Discover free models from configured cloud & local providers")

    m_plan = models_sub.add_parser("plan-download", help="Plan a Hugging Face model download")
    m_plan.add_argument("repo_id")
    m_plan.add_argument("filename")
    m_plan.add_argument("--size-bytes", type=int, default=0)

    # route, benchmark, generate, chat
    r_p = ai_sub.add_parser("route", help="Route a task to the best compatible free model")
    r_p.add_argument("task", help="Task type (e.g. creative_planning, FAST_RESPONSE)")
    r_p.add_argument("--policy", choices=[p.value for p in RoutingPolicy], default=RoutingPolicy.FREE_ONLY.value)
    r_p.add_argument("--lang", default="en", help="Required language code (e.g. en, hi)")

    b_p = ai_sub.add_parser("benchmark", help="Run reproducible benchmark against an eligible model")
    b_p.add_argument("model_id", help="Model ID in format <provider>/<model_id>")

    g_p = ai_sub.add_parser("generate", help="Run single-turn text generation via RAIN Gateway")
    g_p.add_argument("--provider", default="groq", choices=["groq", "gemini", "openrouter"])
    g_p.add_argument("--model", required=True)
    g_p.add_argument("--prompt", required=True)

    c_p = ai_sub.add_parser("chat", help="Run single-turn chat completion via RAIN Gateway")
    c_p.add_argument("--provider", default="groq", choices=["groq", "gemini", "openrouter"])
    c_p.add_argument("--model", required=True)
    c_p.add_argument("--message", required=True)

    # quota, usage, cache, firewall
    ai_sub.add_parser("quota", help="Show observed provider quota & rate-limit state")
    ai_sub.add_parser("usage", help="Show recorded AI usage and zero-cost audit summary")
    cache_p = ai_sub.add_parser("cache", help="Inspect inference cache")
    cache_sub = cache_p.add_subparsers(dest="cache_cmd", required=True)
    cache_sub.add_parser("status", help="Show inference cache statistics")

    fw_p = ai_sub.add_parser("firewall", help="Inspect RAIN Zero-Cost Firewall policy")
    fw_sub = fw_p.add_subparsers(dest="fw_cmd", required=True)
    fw_sub.add_parser("status", help="Show active firewall policy & credential booleans")

    # tools, skills, memory
    tools_p = ai_sub.add_parser("tools", help="Inspect registered AI tools")
    tools_sub = tools_p.add_subparsers(dest="tools_cmd", required=True)
    tools_sub.add_parser("list", help="List registered tools")

    skills_p = ai_sub.add_parser("skills", help="Inspect and validate declarative skills")
    skills_sub = skills_p.add_subparsers(dest="skills_cmd", required=True)
    skills_sub.add_parser("list", help="List skills")
    skills_sub.add_parser("validate", help="Validate all skills against registered tools")

    mem_p = ai_sub.add_parser("memory", help="Manage project-isolated AI memory")
    mem_sub = mem_p.add_subparsers(dest="memory_cmd", required=True)
    mem_l = mem_sub.add_parser("list", help="List memory entries for a project")
    mem_l.add_argument("project_id")
    mem_e = mem_sub.add_parser("export", help="Export memory entries for a project")
    mem_e.add_argument("project_id")
    mem_d = mem_sub.add_parser("delete", help="Delete all memory entries for a project")
    mem_d.add_argument("project_id")
    mem_d.add_argument("--approve", action="store_true", help="Confirm deletion")


def handle_ai_command(args: argparse.Namespace, settings: RainSettings) -> int:
    """Dispatch `rain ai ...` subcommands without ever exposing credentials."""
    hub = ModelHub(settings.workspace_root / ".rain" / "model_hub.db")
    mem = ProjectMemoryStore(settings.workspace_root / ".rain" / "memory.db")
    gateway = RainCloudGateway(settings)
    tool_reg = build_default_tool_registry([settings.workspace_root])
    skill_reg = SkillRegistry()
    res_mgr = AIResourceManager(settings.workspace_root)
    cred_bools = get_credential_presence(workspace_root=settings.workspace_root)

    if args.ai_cmd == "doctor":
        budget = res_mgr.measure_budget()
        payload = {
            "ai_mode": settings.ai_mode,
            "allow_paid_api": settings.allow_paid_api,
            "allow_paid_fallback": settings.allow_paid_fallback,
            "allow_cloud_inference": settings.allow_cloud_inference,
            "allow_local_inference": settings.allow_local_inference,
            "allow_external_media_upload": settings.allow_external_media_upload,
            "credentials_configured": cred_bools,
            "resource_budget": budget.model_dump(mode="json"),
            "registered_models": len(hub.list_models()),
            "tools_count": len(tool_reg.list_tools()),
            "skills_valid": all(v.valid for v in skill_reg.validate_all(tool_reg)),
        }
        print(json.dumps(payload, indent=2))
        return 0

    if args.ai_cmd == "providers":
        if getattr(args, "prov_cmd", None) == "health":
            results = [p.health_check().model_dump(mode="json") for p in gateway.providers.values()]
            print(json.dumps(results, indent=2))
            return 0
        out = [
            {
                "provider_id": pid,
                "has_api_key": p.has_api_key,
                "endpoint": p.endpoint_url,
                "capabilities": p.capabilities().model_dump(mode="json"),
            }
            for pid, p in gateway.providers.items()
        ]
        print(json.dumps(out, indent=2))
        return 0

    if args.ai_cmd == "models":
        if args.models_cmd == "list":
            models = hub.list_models()
            if args.free:
                models = [m for m in models if m.account_eligible or m.cost_classification == "zero_local"]
            print(json.dumps([m.model_dump(mode="json") for m in models], indent=2))
            return 0
        if args.models_cmd == "inspect":
            m = hub.get_model(args.model_id)
            if not m:
                print(json.dumps({"error": f"Model '{args.model_id}' not found."}))
                return 1
            print(m.model_dump_json(indent=2))
            return 0
        if args.models_cmd == "discover":
            summary: dict[str, dict[str, int]] = {}
            for pid, prov in gateway.providers.items():
                if not prov.has_api_key:
                    continue
                discovered = prov.discover_models(refresh=True)
                active_ids: set[str] = set()
                free_count = 0
                for dm in discovered:
                    rec = hub.upsert_cloud_model(dm)
                    active_ids.add(rec.model_id)
                    if dm.account_eligible:
                        free_count += 1
                hub.mark_deprecated_for_provider(pid, active_ids)
                gateway.pulse.record_discovery(pid, authenticated=True, available=True, models_count=len(discovered))
                summary[pid] = {"total_discovered": len(discovered), "verified_free_eligible": free_count}
            print(json.dumps(summary, indent=2))
            return 0
        if args.models_cmd == "plan-download":
            hf = HuggingFaceClient(allow_network=settings.allow_external_services)
            plan = hf.plan_download(args.repo_id, args.filename, settings.models_dir, estimated_size_bytes=args.size_bytes)
            print(plan.model_dump_json(indent=2))
            return 0

    if args.ai_cmd == "route":
        router = ModelRouter(res_mgr)
        decision = router.route(
            RoutingTask(task_type=args.task, required_languages=[args.lang], allow_cloud=settings.allow_cloud_inference),
            hub.list_models(),
            policy=RoutingPolicy(args.policy),
        )
        print(decision.model_dump_json(indent=2))
        return 0 if not decision.blocked else 1

    if args.ai_cmd == "benchmark":
        if "/" not in args.model_id:
            print(json.dumps({"error": "Specify model_id as <provider>/<model_id>"}))
            return 1
        pid, mid = args.model_id.split("/", 1)
        prov = gateway.providers.get(pid)
        if not prov:
            print(json.dumps({"error": f"Provider '{pid}' not configured."}))
            return 1
        prov.discover_models()
        rep = run_model_benchmark(prov, mid)
        print(rep.model_dump_json(indent=2))
        return 0 if rep.measurement_status == "measured" else 1

    if args.ai_cmd == "generate":
        gw_res = gateway.execute_with_failover(
            [(args.provider, args.model)],
            InferenceRequest(model_id=args.model, prompt=args.prompt),
            use_cache=False,
        )
        print(gw_res.model_dump_json(indent=2))
        return 0

    if args.ai_cmd == "chat":
        gw_res = gateway.execute_with_failover(
            [(args.provider, args.model)],
            InferenceRequest(model_id=args.model, messages=[ChatMessage(role="user", content=args.message)]),
            use_cache=False,
        )
        print(gw_res.model_dump_json(indent=2))
        return 0

    if args.ai_cmd == "quota":
        print(json.dumps([q.model_dump(mode="json") for q in gateway.quota.get_all_states()], indent=2))
        return 0

    if args.ai_cmd == "usage":
        print(json.dumps(gateway.cost_tracker.summary(), indent=2))
        return 0

    if args.ai_cmd == "cache" and args.cache_cmd == "status":
        print(gateway.cache.stats().model_dump_json(indent=2))
        return 0

    if args.ai_cmd == "firewall" and args.fw_cmd == "status":
        print(
            json.dumps(
                {
                    "ai_mode": settings.ai_mode,
                    "allow_paid_api": settings.allow_paid_api,
                    "allow_paid_fallback": settings.allow_paid_fallback,
                    "allow_cloud_inference": settings.allow_cloud_inference,
                    "allow_external_media_upload": settings.allow_external_media_upload,
                    "credentials_configured": cred_bools,
                },
                indent=2,
            )
        )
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
