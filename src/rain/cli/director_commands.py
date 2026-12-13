"""CLI subcommands for `rain director ...` (Phase 05)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rain.ai.skills import SkillRegistry
from rain.core.config import RainSettings
from rain.director.creative_critic import assess_creative_plan
from rain.director.creative_skills import register_creative_skills
from rain.director.creative_strategy import generate_and_rank_strategies
from rain.director.execution_engine import execute_editing_plan
from rain.director.intent_engine import extract_creative_brief_deterministic
from rain.director.plan_compiler import compile_storyboard_to_editing_plan, evaluate_plan_capabilities
from rain.director.revision_engine import apply_prompt_revision
from rain.director.script_engine import generate_script_from_storyboard
from rain.director.storyboard import build_storyboard, export_storyboard_html, export_storyboard_markdown
from rain.director.storytelling import compose_story_shots
from rain.timeline.operations import TimelineEditor
from rain.timeline.persistence import load_project, save_project
from rain.vision.footage_index import FootageKnowledgeIndex


def register_director_subcommands(subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """Attach `rain director ...` subcommands to the root parser."""
    dp = subparsers.add_parser("director", help="Autonomous Creative Director, Storyboard, Compiler, and Revisions")
    dsub = dp.add_subparsers(dest="director_cmd", required=True)

    dsub.add_parser("doctor", help="Inspect Creative Director capabilities and creative skills")

    ai_p = dsub.add_parser("analyze-intent", help="Extract structured CreativeBrief from a prompt")
    ai_p.add_argument("--prompt", required=True)

    for cmd_name, help_txt in (
        ("strategies", "Generate and rank creative strategies for a project"),
        ("script", "Generate a structured script grounded in project storyboard"),
        ("plan", "Generate a validated EditingPlan and capability assessment"),
        ("review", "Run layered Critic assessment on planned edit"),
    ):
        p = dsub.add_parser(cmd_name, help=help_txt)
        p.add_argument("project")
        p.add_argument("--prompt", required=True)

    sb_p = dsub.add_parser("storyboard", help="Generate grounded storyboard (JSON, Markdown, HTML)")
    sb_p.add_argument("project")
    sb_p.add_argument("--prompt", required=True)
    sb_p.add_argument("--markdown", default=None)
    sb_p.add_argument("--html", default=None)

    ex_p = dsub.add_parser("execute", help="Compile, validate, and optionally render an EditingPlan")
    ex_p.add_argument("project")
    ex_p.add_argument("--prompt", required=True)
    ex_p.add_argument("--dry-run", action="store_true")
    ex_p.add_argument("--allow-partial-preview", action="store_true")
    ex_p.add_argument("--output", default=None)

    rev_p = dsub.add_parser("revise", help="Apply a targeted prompt-based revision to a project timeline")
    rev_p.add_argument("project")
    rev_p.add_argument("--prompt", required=True)
    rev_p.add_argument("--dry-run", action="store_true")

    hist_p = dsub.add_parser("history", help="Show project operation history")
    hist_p.add_argument("project")


def handle_director_command(args: argparse.Namespace, settings: RainSettings) -> int:
    """Dispatch `rain director ...` subcommands."""
    index = FootageKnowledgeIndex(settings.workspace_root / ".rain" / "footage_index.db")

    if args.director_cmd == "doctor":
        reg = register_creative_skills(SkillRegistry())
        creative = [s.skill_id for s in reg.list_skills() if "rain.skill.creative." in s.skill_id]
        print(
            json.dumps(
                {
                    "creative_skills_count": len(creative),
                    "creative_skills": creative,
                    "external_media_upload": settings.allow_external_media_upload,
                    "zero_cost_mode": settings.ai_mode,
                },
                indent=2,
            )
        )
        return 0

    if args.director_cmd == "analyze-intent":
        brief = extract_creative_brief_deterministic(args.prompt)
        print(brief.model_dump_json(indent=2))
        return 0

    proj_path = Path(args.project).resolve()
    proj_file = proj_path / "project.json" if proj_path.is_dir() else proj_path
    project = load_project(proj_file)

    if args.director_cmd == "history":
        print(json.dumps([op.model_dump(mode="json") for op in project.operation_history], indent=2))
        return 0

    if args.director_cmd == "revise":
        editor = TimelineEditor(project)
        res = apply_prompt_revision(editor, args.prompt)
        if not args.dry_run:
            save_project(editor.project, proj_file)
        print(res.model_dump_json(indent=2))
        return 0

    brief = extract_creative_brief_deterministic(args.prompt)
    if args.director_cmd == "strategies":
        strats = generate_and_rank_strategies(brief, project)
        print(json.dumps([s.model_dump(mode="json") for s in strats], indent=2))
        return 0

    shots, disclosures = compose_story_shots(brief, project, index)
    sb = build_storyboard(brief, project, shots, index, disclosures=disclosures)

    if args.director_cmd == "storyboard":
        if args.markdown:
            export_storyboard_markdown(sb, Path(args.markdown))
        if args.html:
            export_storyboard_html(sb, Path(args.html))
        print(sb.model_dump_json(indent=2))
        return 0

    if args.director_cmd == "script":
        script = generate_script_from_storyboard(brief, sb)
        print(script.model_dump_json(indent=2))
        return 0

    plan = compile_storyboard_to_editing_plan(sb, brief, project)

    if args.director_cmd == "plan":
        cap = evaluate_plan_capabilities(plan, project)
        print(json.dumps({"editing_plan": plan.model_dump(mode="json"), "capabilities": cap.model_dump(mode="json")}, indent=2))
        return 0

    if args.director_cmd == "review":
        critic = assess_creative_plan(brief=brief, storyboard=sb, editing_plan=plan, project=project, index=index)
        print(critic.model_dump_json(indent=2))
        return 0 if critic.approved else 1

    if args.director_cmd == "execute":
        editor = TimelineEditor(project)
        out_mp4 = Path(args.output) if args.output else (proj_file.parent / "renders" / "director_output.mp4")
        out_otio = proj_file.parent / "director_timeline.otio"
        rep = execute_editing_plan(
            plan,
            editor,
            project_file=None if args.dry_run else proj_file,
            render_output_path=None if args.dry_run else out_mp4,
            otio_output_path=None if args.dry_run else out_otio,
            dry_run=args.dry_run,
            allow_partial_preview=args.allow_partial_preview,
        )
        print(rep.model_dump_json(indent=2))
        return 0

    return 1
