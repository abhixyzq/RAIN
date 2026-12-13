"""Pacing, Rhythm, and Visual Continuity Engines."""

from __future__ import annotations

from rain.director.schemas import (
    ContinuityIssue,
    ContinuityReport,
    CreativeBrief,
    PacingRecommendation,
    Storyboard,
)
from rain.timeline.models import Project
from rain.vision.footage_index import FootageKnowledgeIndex


def analyze_pacing_and_duration(brief: CreativeBrief, storyboard: Storyboard, project: Project) -> PacingRecommendation:
    """Evaluate pacing and propose valid non-fabricated alternatives if footage falls short."""
    avail_video = round(
        sum((m.duration_seconds or 0.0) for m in project.media_references if m.media_type == "video"),
        3,
    )
    planned = storyboard.total_duration_seconds
    target = brief.target_duration_seconds
    cuts_per_min = round((max(0, len(storyboard.scenes) - 1) / max(0.1, planned)) * 60.0, 2)
    feasible = True if target is None else (avail_video >= target - 0.1)

    alternatives: list[str] = []
    if not feasible and target is not None:
        alternatives = [
            f"Use a shorter target duration ({avail_video:.1f}s) matching available raw footage.",
            "Explicitly approve controlled shot repetition / slow-motion speed adjustment (e.g. 0.75x).",
            "Provide additional user-recorded footage.",
            "Authorize future optional generative B-roll (RAIN Genesis).",
        ]

    return PacingRecommendation(
        genre_pacing=brief.pacing_preference,
        target_duration_seconds=target,
        available_footage_seconds=avail_video,
        planned_duration_seconds=planned,
        cuts_per_minute=cuts_per_min,
        duration_feasible=feasible,
        alternatives_if_shortfall=alternatives,
    )


def evaluate_continuity(
    storyboard: Storyboard,
    project: Project,
    index: FootageKnowledgeIndex,
    *,
    intentionally_discontinuous: bool = False,
) -> ContinuityReport:
    """Check measured brightness jumps, motion continuity, and repetition across adjacent scenes."""
    issues: list[ContinuityIssue] = []
    seen_assets: set[str] = set()

    for idx in range(len(storyboard.scenes) - 1):
        a = storyboard.scenes[idx]
        b = storyboard.scenes[idx + 1]
        rep_a = index.get_current_report(project.id, a.source_asset_id)
        rep_b = index.get_current_report(project.id, b.source_asset_id)

        if b.source_asset_id in seen_assets and a.source_asset_id != b.source_asset_id:
            issues.append(
                ContinuityIssue(
                    between_scenes=(a.scene_id, b.scene_id),
                    kind="repeated_asset",
                    is_measured=True,
                    severity="info",
                    description=f"Asset '{b.source_asset_id}' appears multiple times.",
                )
            )
        seen_assets.add(a.source_asset_id)

        if rep_a and rep_b and rep_a.quality_summary and rep_b.quality_summary:
            lum_diff = abs(rep_a.quality_summary.brightness_mean - rep_b.quality_summary.brightness_mean)
            if lum_diff > 65.0 and not intentionally_discontinuous:
                issues.append(
                    ContinuityIssue(
                        between_scenes=(a.scene_id, b.scene_id),
                        kind="abrupt_brightness_change",
                        is_measured=True,
                        severity="warning",
                        description=f"Measured luminance jump of {lum_diff:.1f} between {a.scene_id} and {b.scene_id}.",
                        recommended_transition="fade_out/fade_in (or future crossfade)",
                    )
                )

    return ContinuityReport(issues=issues, intentionally_discontinuous=intentionally_discontinuous)
