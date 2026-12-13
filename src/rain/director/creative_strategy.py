"""Adaptable Creative Strategy Engine & Strategy Ranker (no rigid templates)."""

from __future__ import annotations

from rain.director.brand_engine import ReferenceDirectionGuidance
from rain.director.schemas import CreativeBrief, CreativeStrategy
from rain.timeline.models import Project


def generate_and_rank_strategies(
    brief: CreativeBrief,
    project: Project,
    *,
    reference_guidance: ReferenceDirectionGuidance | None = None,
) -> list[CreativeStrategy]:
    """Generate multiple adaptable creative strategies grounded in real project assets and rank them."""
    video_refs = [m for m in project.media_references if m.media_type == "video"]
    audio_refs = [m for m in project.media_references if m.media_type == "audio"]
    total_video_dur = round(sum((m.duration_seconds or 0.0) for m in video_refs), 2)
    req_ids = [m.asset_id for m in video_refs] + [m.asset_id for m in audio_refs]

    target_dur = brief.target_duration_seconds or max(1.0, total_video_dur)
    expected_dur = min(target_dur, total_video_dur) if total_video_dur > 0 else 0.0
    missing: list[str] = []
    if not video_refs:
        missing.append("No video assets registered in project.")
    if brief.target_duration_seconds and total_video_dur < brief.target_duration_seconds:
        missing.append(
            f"Requested {brief.target_duration_seconds:.1f}s exceeds available raw video ({total_video_dur:.1f}s)."
        )

    ref_note = (
        f"Aligned with reference pacing ({reference_guidance.pacing_profile}, {reference_guidance.target_cuts_per_minute} cuts/min)."
        if reference_guidance
        else "Adapted dynamically to available footage durations."
    )

    candidates = [
        CreativeStrategy(
            name="Hook-and-Reveal Dynamic Cut",
            concept=f"Open with highest-impact visual hook, build momentum across varied shots, close cleanly. {ref_note}",
            narrative_structure="hook -> supporting_progression -> detail_highlight -> closing_reveal",
            opening_hook="Highest technical-quality & motion-balanced opening shot.",
            visual_progression="Alternating shot scales and brightness/motion contrast.",
            pacing_strategy=f"{brief.pacing_preference} pacing with trimmed transitions.",
            shot_selection_strategy="Rank by B-roll suitability, sharpness, and visual diversity; avoid repetition.",
            emotional_progression=f"{brief.emotional_tone} build-up toward closing shot.",
            audio_direction="Include project audio track with balanced volume and smooth fade-in/out.",
            typography_direction=brief.typography_preference or "Clean minimal titles (future RAIN Motion)",
            color_direction=brief.color_preference or "Preserve natural source color (future RAIN Color)",
            closing_approach="Clean fade-out on strongest closing frame.",
            expected_duration_seconds=expected_dur,
            required_asset_ids=req_ids,
            missing_assets=missing,
            required_capabilities=["ffmpeg_render", "timeline_compilation", *brief.unsupported_requirements],
        ),
        CreativeStrategy(
            name="Steady Narrative Showcase",
            concept="Longer, contemplative shot holds prioritizing visual continuity and smooth camera motion.",
            narrative_structure="establishing -> steady_sequence -> closing_hold",
            opening_hook="Wide/balanced establishing shot.",
            visual_progression="Smooth brightness and motion continuity across consecutive cuts.",
            pacing_strategy="moderate to slow pacing",
            shot_selection_strategy="Prioritize stability and exposure consistency.",
            emotional_progression="Calm, premium build.",
            audio_direction="Gentle audio bed with fade-in/out.",
            typography_direction=brief.typography_preference or "Subtle lower-thirds (future)",
            color_direction=brief.color_preference or "Natural",
            closing_approach="Gradual fade-out.",
            expected_duration_seconds=expected_dur,
            required_asset_ids=req_ids,
            missing_assets=missing,
            required_capabilities=["ffmpeg_render", "timeline_compilation", *brief.unsupported_requirements],
        ),
    ]

    for strat in candidates:
        score = 0.55
        reasons: list[str] = []
        if video_refs:
            score += 0.25
            reasons.append(f"Grounded in {len(video_refs)} real video asset(s).")
        if brief.pacing_preference in strat.pacing_strategy or (
            brief.genre == "product_advertisement" and "Hook" in strat.name
        ):
            score += 0.15
            reasons.append("Strong alignment with prompt genre & pacing.")
        if brief.unsupported_requirements:
            score -= 0.15
            reasons.append(f"Requires {len(brief.unsupported_requirements)} unsupported future capabilities.")
        if missing:
            score -= 0.10
            reasons.append("Duration or asset shortfall disclosed.")
        strat.feasibility_score = round(max(0.0, min(1.0, score)), 3)
        strat.ranking_reasons = reasons

    candidates.sort(key=lambda s: s.feasibility_score, reverse=True)
    return candidates
