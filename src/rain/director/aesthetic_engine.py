"""Creative Aesthetic Engine: separates recommendations from renderer-executable operations."""

from __future__ import annotations

from rain.director.schemas import AestheticDirection, CreativeBrief


def derive_aesthetic_direction(brief: CreativeBrief) -> AestheticDirection:
    """Produce aesthetic direction while explicitly distinguishing future effects from executable ops."""
    executable = ["aspect_ratio_preserving_scale", "fade_in", "fade_out", "audio_volume_balance"]
    future = list(brief.unsupported_requirements)
    if brief.color_preference and "Cinematic color grading / LUTs" not in future:
        future.append(f"Color grading: {brief.color_preference}")
    if brief.typography_preference and "Animated/kinetic typography" not in future:
        future.append(f"Typography: {brief.typography_preference}")

    return AestheticDirection(
        color_palette=brief.color_preference or "natural",
        contrast_mood="high_contrast" if brief.visual_style == "cinematic" else "balanced",
        saturation_mood="rich" if brief.emotional_tone == "energetic" else "natural",
        typography_style=brief.typography_preference or "clean_modern",
        transition_style=brief.transition_preference or "cut",
        executable_operations=executable,
        recommended_future_effects=future,
    )
