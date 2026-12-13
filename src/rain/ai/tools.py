"""RAIN Tool Registry: typed, permission-checked wrappers over verified RAIN capabilities."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

from rain.ai.guardian import RainGuardian
from rain.ai.structured import ToolCallResult
from rain.core.config import load_settings
from rain.media.assets import AssetRegistry
from rain.media.scanner import inspect_media_file
from rain.system.capabilities import evaluate_capabilities
from rain.system.dependencies import inspect_dependencies
from rain.system.hardware import detect_hardware
from rain.timeline.operations import validate_timeline
from rain.timeline.persistence import load_project


class ToolSpec(BaseModel):
    """Metadata and security contract for a registered RAIN tool."""

    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    permission_required: str = "project.read"
    side_effects: str = "none"
    resource_requirements: str = "low_cpu"
    timeout_seconds: float = 15.0
    risk_level: Literal["read_only", "state_changing", "restricted"] = "read_only"
    is_read_only: bool = True


class ToolExecutionLog(BaseModel):
    """Audit log entry for a tool execution."""

    tool_name: str
    allowed: bool
    success: bool
    duration_ms: float
    error: str = ""


class ToolRegistry:
    """Registry of typed RAIN tools enforced by RAIN Guardian."""

    def __init__(self) -> None:
        self._specs: dict[str, ToolSpec] = {}
        self._handlers: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {}
        self.execution_logs: list[ToolExecutionLog] = []

    def register(
        self,
        spec: ToolSpec,
        handler: Callable[[dict[str, Any]], dict[str, Any]],
    ) -> None:
        self._specs[spec.name] = spec
        self._handlers[spec.name] = handler

    def list_tools(self) -> list[ToolSpec]:
        return list(self._specs.values())

    def get_spec(self, name: str) -> ToolSpec:
        if name not in self._specs:
            raise KeyError(f"Tool '{name}' is not registered.")
        return self._specs[name]

    def execute(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        guardian: RainGuardian | None = None,
    ) -> ToolCallResult:
        start = time.monotonic()
        if name not in self._specs:
            return ToolCallResult(tool_name=name, success=False, error=f"Unknown tool '{name}'.")

        spec = self._specs[name]
        active_guardian = guardian or RainGuardian()
        try:
            active_guardian.authorize_tool_call(
                name,
                is_read_only=spec.is_read_only,
                arguments=arguments,
            )
        except Exception as exc:
            elapsed = round((time.monotonic() - start) * 1000.0, 2)
            self.execution_logs.append(
                ToolExecutionLog(tool_name=name, allowed=False, success=False, duration_ms=elapsed, error=str(exc))
            )
            return ToolCallResult(tool_name=name, success=False, error=str(exc), duration_ms=elapsed)

        try:
            data = self._handlers[name](arguments)
            elapsed = round((time.monotonic() - start) * 1000.0, 2)
            self.execution_logs.append(
                ToolExecutionLog(tool_name=name, allowed=True, success=True, duration_ms=elapsed)
            )
            return ToolCallResult(tool_name=name, success=True, data=data, duration_ms=elapsed)
        except Exception as exc:
            elapsed = round((time.monotonic() - start) * 1000.0, 2)
            self.execution_logs.append(
                ToolExecutionLog(tool_name=name, allowed=True, success=False, duration_ms=elapsed, error=str(exc))
            )
            return ToolCallResult(tool_name=name, success=False, error=str(exc), duration_ms=elapsed)


def build_default_tool_registry(approved_roots: list[Path] | None = None) -> ToolRegistry:
    """Create a ToolRegistry wired to verified Phase 01 & Phase 02 read-only tools."""
    reg = ToolRegistry()

    reg.register(
        ToolSpec(
            name="rain.system.hardware",
            description="Retrieve host OS, CPU, RAM, GPU, disk, and FFmpeg hardware information.",
            input_schema={"type": "object", "properties": {}},
            output_schema={"type": "object"},
        ),
        lambda _args: detect_hardware().model_dump(mode="json"),
    )

    reg.register(
        ToolSpec(
            name="rain.render.capabilities",
            description="Retrieve RAIN capability registry and hardware execution profile.",
            input_schema={"type": "object", "properties": {}},
            output_schema={"type": "object"},
        ),
        lambda _args: evaluate_capabilities(
            load_settings(), detect_hardware(), inspect_dependencies()
        ).model_dump(mode="json"),
    )

    reg.register(
        ToolSpec(
            name="rain.media.inspect",
            description="Inspect a local media file using FFprobe (read-only).",
            input_schema={"type": "object", "properties": {"file_path": {"type": "string"}}, "required": ["file_path"]},
            output_schema={"type": "object"},
        ),
        lambda args: inspect_media_file(args["file_path"], approved_roots=approved_roots).model_dump(mode="json"),
    )

    reg.register(
        ToolSpec(
            name="rain.assets.list",
            description="List registered media assets from a SQLite asset registry.",
            input_schema={"type": "object", "properties": {"db_path": {"type": "string"}}, "required": ["db_path"]},
            output_schema={"type": "object"},
        ),
        lambda args: {
            "assets": [a.model_dump(mode="json") for a in AssetRegistry(Path(args["db_path"])).list_assets()]
        },
    )

    reg.register(
        ToolSpec(
            name="rain.assets.metadata",
            description="Retrieve metadata for a single asset ID from a SQLite asset registry.",
            input_schema={
                "type": "object",
                "properties": {"db_path": {"type": "string"}, "asset_id": {"type": "string"}},
                "required": ["db_path", "asset_id"],
            },
            output_schema={"type": "object"},
        ),
        lambda args: (
            AssetRegistry(Path(args["db_path"])).get_asset(args["asset_id"]).model_dump(mode="json")
            if AssetRegistry(Path(args["db_path"])).get_asset(args["asset_id"])
            else {"error": "Asset not found"}
        ),
    )

    reg.register(
        ToolSpec(
            name="rain.project.settings",
            description="Inspect RAIN project metadata, media references, and output settings.",
            input_schema={"type": "object", "properties": {"project_path": {"type": "string"}}, "required": ["project_path"]},
            output_schema={"type": "object"},
        ),
        lambda args: {
            k: v
            for k, v in load_project(args["project_path"], approved_roots=approved_roots)
            .model_dump(mode="json")
            .items()
            if k in {"id", "name", "schema_version", "project_version", "output_settings", "media_references"}
        },
    )

    reg.register(
        ToolSpec(
            name="rain.timeline.summary",
            description="Read active timeline tracks, clips, and duration summary.",
            input_schema={"type": "object", "properties": {"project_path": {"type": "string"}}, "required": ["project_path"]},
            output_schema={"type": "object"},
        ),
        lambda args: (
            lambda tl: {
                "id": tl.id,
                "name": tl.name,
                "duration_seconds": round(tl.duration.to_seconds(), 3),
                "tracks": [
                    {"id": t.id, "name": t.name, "kind": t.kind, "clip_count": len(t.clips)}
                    for t in tl.tracks
                ],
            }
        )(load_project(args["project_path"], approved_roots=approved_roots).get_active_timeline()),
    )

    reg.register(
        ToolSpec(
            name="rain.timeline.validate",
            description="Validate a project's active timeline structure and transitions.",
            input_schema={"type": "object", "properties": {"project_path": {"type": "string"}}, "required": ["project_path"]},
            output_schema={"type": "object"},
        ),
        lambda args: (
            lambda errs: {"valid": not errs, "errors": errs}
        )(validate_timeline(load_project(args["project_path"], approved_roots=approved_roots).get_active_timeline())),
    )

    # Phase 04 Footage Intelligence Read-Only Tools
    from rain.vision.footage_index import FootageKnowledgeIndex, FootageSearchQuery, ShotRankingPriorities

    def _idx(args: dict[str, Any]) -> FootageKnowledgeIndex:
        return FootageKnowledgeIndex(Path(args["index_db_path"]))

    reg.register(
        ToolSpec(
            name="rain.vision.list_analyzed",
            description="List analyzed footage reports for a project.",
            input_schema={"type": "object", "properties": {"index_db_path": {"type": "string"}, "project_id": {"type": "string"}}, "required": ["index_db_path", "project_id"]},
            output_schema={"type": "object"},
        ),
        lambda args: {"reports": [{"asset_id": r.asset_id, "source_path": r.source_path, "duration_seconds": r.duration_seconds, "scenes": len(r.scenes)} for r in _idx(args).list_project_reports(args["project_id"])]},
    )

    reg.register(
        ToolSpec(
            name="rain.vision.search_scenes",
            description="Search analyzed project scenes with timestamp-grounded results.",
            input_schema={"type": "object", "properties": {"index_db_path": {"type": "string"}, "project_id": {"type": "string"}, "query": {"type": "string"}}, "required": ["index_db_path", "project_id", "query"]},
            output_schema={"type": "object"},
        ),
        lambda args: {"hits": [h.model_dump(mode="json") for h in _idx(args).search(FootageSearchQuery(project_id=args["project_id"], query_text=args["query"]))]},
    )

    reg.register(
        ToolSpec(
            name="rain.vision.quality",
            description="Retrieve visual quality measurements for an analyzed asset.",
            input_schema={"type": "object", "properties": {"index_db_path": {"type": "string"}, "project_id": {"type": "string"}, "asset_id": {"type": "string"}}, "required": ["index_db_path", "project_id", "asset_id"]},
            output_schema={"type": "object"},
        ),
        lambda args: (lambda r: r.quality_summary.model_dump(mode="json") if r and r.quality_summary else {"status": "unavailable"})(_idx(args).get_current_report(args["project_id"], args["asset_id"])),
    )

    reg.register(
        ToolSpec(
            name="rain.vision.shots",
            description="Retrieve cinematography shot classifications for an analyzed asset.",
            input_schema={"type": "object", "properties": {"index_db_path": {"type": "string"}, "project_id": {"type": "string"}, "asset_id": {"type": "string"}}, "required": ["index_db_path", "project_id", "asset_id"]},
            output_schema={"type": "object"},
        ),
        lambda args: (lambda r: {"shots": [s.shot.model_dump(mode="json") for s in r.scenes if s.shot]} if r else {"shots": []})(_idx(args).get_current_report(args["project_id"], args["asset_id"])),
    )

    reg.register(
        ToolSpec(
            name="rain.vision.find_broll",
            description="Rank and return best B-roll candidate scenes for a project.",
            input_schema={"type": "object", "properties": {"index_db_path": {"type": "string"}, "project_id": {"type": "string"}}, "required": ["index_db_path", "project_id"]},
            output_schema={"type": "object"},
        ),
        lambda args: {"candidates": [h.model_dump(mode="json") for h in _idx(args).search(FootageSearchQuery(project_id=args["project_id"], query_text=""), priorities=ShotRankingPriorities(genre="cinematic_broll"))]},
    )

    return reg
