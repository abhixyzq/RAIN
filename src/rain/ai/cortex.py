"""RAIN Cortex: structured context assembly, prioritization, and token-budget truncation."""

from __future__ import annotations

from pydantic import BaseModel, Field

from rain.ai.guardian import wrap_untrusted_content
from rain.timeline.models import Project


def estimate_tokens(text: str) -> int:
    """Fast deterministic token-count estimator (~4 chars per token)."""
    return max(1, (len(text) + 3) // 4) if text else 0


class ContextSegment(BaseModel):
    """Prioritized unit of context for LLM prompts."""

    name: str
    priority: int = Field(ge=0, le=100)  # Higher = more important
    content: str
    is_protected: bool = False  # Protected segments (policies, core instructions) are never truncated


class AssembledContext(BaseModel):
    """Final budget-checked context ready for inference."""

    system_prompt: str
    user_context: str
    estimated_tokens: int
    truncated_segments: list[str] = Field(default_factory=list)


class RainCortex:
    """Builds prioritized, constraint-preserving AI context within token budgets."""

    def assemble(
        self,
        system_instructions: str,
        segments: list[ContextSegment],
        *,
        token_budget: int = 4096,
    ) -> AssembledContext:
        sys_tokens = estimate_tokens(system_instructions)
        remaining_budget = max(256, token_budget - sys_tokens)

        ordered = sorted(segments, key=lambda s: (s.is_protected, s.priority), reverse=True)
        chosen: list[str] = []
        truncated: list[str] = []
        used_tokens = 0

        for seg in ordered:
            seg_tokens = estimate_tokens(seg.content)
            if used_tokens + seg_tokens <= remaining_budget:
                chosen.append(f"## {seg.name}\n{seg.content}")
                used_tokens += seg_tokens
            elif seg.is_protected:
                # Always keep protected constraints even if tight
                chosen.append(f"## {seg.name}\n{seg.content}")
                used_tokens += seg_tokens
            else:
                avail_chars = max(0, (remaining_budget - used_tokens) * 4)
                if avail_chars >= 80:
                    chosen.append(f"## {seg.name} (truncated)\n{seg.content[:avail_chars]}...")
                    used_tokens = remaining_budget
                truncated.append(seg.name)

        user_ctx = "\n\n".join(chosen)
        return AssembledContext(
            system_prompt=system_instructions,
            user_context=user_ctx,
            estimated_tokens=sys_tokens + estimate_tokens(user_ctx),
            truncated_segments=truncated,
        )

    @staticmethod
    def summarize_project(project: Project) -> str:
        """Create a compact, safe text summary of a RAIN project (never raw media bytes)."""
        tl = project.get_active_timeline()
        lines = [
            f"Project: {project.name} (id={project.id}, version={project.project_version})",
            f"Output: {project.output_settings.width}x{project.output_settings.height} @ "
            f"{project.output_settings.frame_rate_num}/{project.output_settings.frame_rate_den} fps ({project.output_settings.codec})",
            f"Active Timeline: {tl.name} (duration={tl.duration.to_seconds():.2f}s, tracks={len(tl.tracks)})",
            f"Media References ({len(project.media_references)}) — use Alias (e.g. A1) or exact asset_id as target_id:",
        ]
        for idx, ref in enumerate(project.media_references[:20], start=1):
            alias = f"A{idx}"
            name = ref.file_path.replace("\\", "/").rsplit("/", 1)[-1]
            safe_ref = wrap_untrusted_content(
                "media_reference",
                f"alias={alias} | asset_id={ref.asset_id} | name={name} | type={ref.media_type} | dur={ref.duration_seconds}s",
            )
            lines.append(safe_ref)
        return "\n".join(lines)
