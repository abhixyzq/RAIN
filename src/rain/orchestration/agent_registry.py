"""Logical Agent Registry with Scoped Permissions (No Separate LLM Required per Role)."""

from __future__ import annotations

from rain.orchestration.schemas import AgentCapability, AgentDefinition, PermissionLevel


class AgentRegistry:
    """Registry of specialized logical production roles and tool permissions."""

    def __init__(self) -> None:
        self._roles: dict[str, AgentDefinition] = {
            r.role_id: r
            for r in [
                AgentDefinition(
                    role_id="supervisor",
                    display_name="Master Supervisor",
                    purpose="Plan DAGs, coordinate agents, enforce approvals, and verify completion.",
                    allowed_permissions=["READ_ONLY", "PROJECT_WRITE"],
                    allowed_tools=["plan_workflow", "checkpoint_save", "verify_manifest"],
                ),
                AgentDefinition(
                    role_id="creative_director",
                    display_name="Creative Director",
                    purpose="Generate structured ProductionPlan via authorized free cloud reasoning.",
                    allowed_permissions=["READ_ONLY", "EXTERNAL_INFERENCE"],
                    allowed_tools=["cloud_structured_plan"],
                    capabilities=[AgentCapability(name="structured_planning", requires_llm=True)],
                ),
                AgentDefinition(
                    role_id="footage_analyst",
                    display_name="Footage Analyst",
                    purpose="Inspect local source media durations, streams, and hashes deterministically.",
                    allowed_permissions=["READ_ONLY"],
                    allowed_tools=["inspect_media_file", "compute_full_sha256"],
                ),
                AgentDefinition(
                    role_id="editing_agent",
                    display_name="Timeline Editor",
                    purpose="Compile validated shots, transitions, and grading into canonical Timeline.",
                    allowed_permissions=["PROJECT_WRITE"],
                    allowed_tools=["add_clip", "add_transition", "apply_grade"],
                ),
                AgentDefinition(
                    role_id="motion_designer",
                    display_name="Motion Designer",
                    purpose="Build kinetic titles, particles, and animated motion compositions.",
                    allowed_permissions=["PROJECT_WRITE", "RENDER_OUTPUT"],
                    allowed_tools=["render_motion_composition", "apply_motion_revision"],
                ),
                AgentDefinition(
                    role_id="sound_engineer",
                    display_name="Sound Engineer",
                    purpose="Synthesize procedural SFX/ambient audio, mix, duck, and master.",
                    allowed_permissions=["GENERATE_ASSET", "RENDER_OUTPUT"],
                    allowed_tools=["synthesize_procedural_sfx", "master_audio"],
                ),
                AgentDefinition(
                    role_id="asset_generator",
                    display_name="Asset Generator",
                    purpose="Generate procedural studio backgrounds via zero-cost firewall.",
                    allowed_permissions=["GENERATE_ASSET"],
                    allowed_tools=["execute_generation_request"],
                ),
                AgentDefinition(
                    role_id="render_agent",
                    display_name="Render Agent",
                    purpose="Render final 1080p MP4 and export editable OTIO timeline.",
                    allowed_permissions=["RENDER_OUTPUT", "PROJECT_WRITE"],
                    allowed_tools=["ffmpeg_render", "export_otio_file"],
                ),
                AgentDefinition(
                    role_id="quality_inspector",
                    display_name="Quality Inspector",
                    purpose="Verify rendered streams, duration, resolution, and source integrity.",
                    allowed_permissions=["READ_ONLY"],
                    allowed_tools=["inspect_media_file", "verify_hashes"],
                ),
                AgentDefinition(
                    role_id="security_guardian",
                    display_name="Security Guardian",
                    purpose="Validate permissions, zero-cost policy, and block unsafe tool calls.",
                    allowed_permissions=["READ_ONLY"],
                    allowed_tools=["authorize_permission"],
                ),
            ]
        }

    def list_roles(self) -> list[AgentDefinition]:
        return list(self._roles.values())

    def get_role(self, role_id: str) -> AgentDefinition | None:
        return self._roles.get(role_id)

    def authorize_tool_permission(self, role_id: str, required: PermissionLevel) -> bool:
        role = self.get_role(role_id)
        if role is None:
            return False
        return required in role.allowed_permissions
