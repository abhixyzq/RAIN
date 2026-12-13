"""RAIN Declarative Skills Engine (framework-independent, no arbitrary script execution)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from rain.ai.tools import ToolRegistry


class SkillDefinition(BaseModel):
    """Declarative skill specification."""

    skill_id: str
    name: str
    version: str = "1.0.0"
    purpose: str
    supported_task_types: list[str]
    required_model_capabilities: list[str] = Field(default_factory=list)
    required_tools: list[str] = Field(default_factory=list)
    input_schema: dict[str, Any] = Field(default_factory=dict)
    output_schema: dict[str, Any] = Field(default_factory=dict)
    workflow_constraints: list[str] = Field(default_factory=list)
    resource_requirements: str = "low"
    permission_requirements: list[str] = Field(default_factory=lambda: ["project.read"])
    validation_rules: list[str] = Field(default_factory=list)
    provenance: str = "builtin"
    requires_ai_inference: bool = False
    verification_status: Literal["verified", "unverified"] = "unverified"


class SkillValidationResult(BaseModel):
    """Validation report for a skill definition."""

    skill_id: str
    valid: bool
    errors: list[str] = Field(default_factory=list)


def builtin_skills() -> list[SkillDefinition]:
    """Return RAIN's initial declarative skills."""
    return [
        SkillDefinition(
            skill_id="rain.skill.project_analysis",
            name="Project Analysis",
            purpose="Analyze project structure, output settings, and timeline readiness using read-only tools.",
            supported_task_types=["project_analysis"],
            required_tools=["rain.project.settings", "rain.timeline.summary", "rain.timeline.validate"],
            requires_ai_inference=False,
            verification_status="verified",
        ),
        SkillDefinition(
            skill_id="rain.skill.media_inventory_analysis",
            name="Media Inventory Analysis",
            purpose="Inspect registered project media assets and summarize codecs, durations, and missing files.",
            supported_task_types=["media_inventory"],
            required_tools=["rain.assets.list", "rain.media.inspect"],
            requires_ai_inference=False,
            verification_status="verified",
        ),
        SkillDefinition(
            skill_id="rain.skill.timeline_understanding",
            name="Timeline Understanding",
            purpose="Summarize multi-track timeline clips, markers, and timing structure.",
            supported_task_types=["timeline_understanding"],
            required_tools=["rain.timeline.summary"],
            requires_ai_inference=True,
            verification_status="unverified",
        ),
        SkillDefinition(
            skill_id="rain.skill.editing_intent_extraction",
            name="Editing Intent Extraction",
            purpose="Extract structured CreativeIntent and EditingPlan from natural language instructions.",
            supported_task_types=["creative_planning", "intent_extraction"],
            required_model_capabilities=["structured_generation"],
            required_tools=["rain.project.settings", "rain.timeline.summary"],
            requires_ai_inference=True,
            verification_status="unverified",
        ),
        SkillDefinition(
            skill_id="rain.skill.resource_aware_model_selection",
            name="Resource-Aware Model Selection",
            purpose="Measure host RAM/GPU budget and route to the best zero-cost compatible model.",
            supported_task_types=["model_routing"],
            required_tools=["rain.system.hardware", "rain.render.capabilities"],
            requires_ai_inference=False,
            verification_status="verified",
        ),
    ]


class SkillRegistry:
    """Manages discovery, registration, and validation of declarative RAIN skills."""

    def __init__(self) -> None:
        self._skills: dict[str, SkillDefinition] = {}
        for s in builtin_skills():
            self._skills[s.skill_id] = s

    def list_skills(self) -> list[SkillDefinition]:
        return list(self._skills.values())

    def get_skill(self, skill_id: str) -> SkillDefinition | None:
        return self._skills.get(skill_id)

    def register(self, skill: SkillDefinition) -> None:
        self._skills[skill.skill_id] = skill

    def discover_from_directory(self, skills_dir: Path) -> list[SkillDefinition]:
        """Load declarative `.skill.json` manifests without executing any scripts."""
        root = skills_dir.resolve()
        if not root.is_dir():
            return []
        loaded: list[SkillDefinition] = []
        for path in sorted(root.rglob("*.skill.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            skill = SkillDefinition.model_validate(data)
            skill.provenance = f"local:{path}"
            self.register(skill)
            loaded.append(skill)
        return loaded

    def validate_skill(self, skill: SkillDefinition, tool_registry: ToolRegistry) -> SkillValidationResult:
        errors: list[str] = []
        available_tools = {t.name for t in tool_registry.list_tools()}
        for req_tool in skill.required_tools:
            if req_tool not in available_tools:
                errors.append(f"Required tool '{req_tool}' is not registered.")
        if not skill.skill_id or not skill.purpose:
            errors.append("Skill must have non-empty skill_id and purpose.")
        return SkillValidationResult(skill_id=skill.skill_id, valid=not errors, errors=errors)

    def validate_all(self, tool_registry: ToolRegistry) -> list[SkillValidationResult]:
        return [self.validate_skill(s, tool_registry) for s in self._skills.values()]
