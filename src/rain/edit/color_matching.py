"""Explainable Automatic Color Matching between source and reference frames."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from rain.edit.color_correction import ColorCorrectionParams
from rain.edit.color_scopes import compute_color_scopes


class ColorMatchResult(BaseModel):
    """Derived color correction parameters with before/after explainability."""

    intensity: float
    correction: ColorCorrectionParams
    luma_delta_before: float
    contrast_ratio_before: float
    explanation: list[str] = Field(default_factory=list)


def compute_color_match(
    source_frame: Path | str,
    reference_frame: Path | str,
    *,
    intensity: float = 0.65,
) -> ColorMatchResult:
    """Derive bounded primary color correction to softly match source toward reference."""
    k = max(0.0, min(1.0, intensity))
    src = compute_color_scopes(source_frame)
    ref = compute_color_scopes(reference_frame)

    luma_diff = ref.luma_mean - src.luma_mean
    brightness = max(-0.4, min(0.4, (luma_diff / 255.0) * k))

    contrast_ratio = (ref.luma_std / max(1.0, src.luma_std)) if src.luma_std > 0 else 1.0
    contrast = max(0.75, min(1.35, 1.0 + (contrast_ratio - 1.0) * 0.5 * k))

    sat_ratio = (ref.saturation_mean / max(1.0, src.saturation_mean)) if src.saturation_mean > 0 else 1.0
    saturation = max(0.75, min(1.35, 1.0 + (sat_ratio - 1.0) * 0.5 * k))

    # White-balance warmth shift based on R - B difference
    src_warmth = src.r_mean - src.b_mean
    ref_warmth = ref.r_mean - ref.b_mean
    temp = max(-0.5, min(0.5, ((ref_warmth - src_warmth) / 128.0) * k))

    corr = ColorCorrectionParams(
        brightness=round(brightness, 4),
        contrast=round(contrast, 4),
        saturation=round(saturation, 4),
        temperature=round(temp, 4),
    )
    return ColorMatchResult(
        intensity=k,
        correction=corr,
        luma_delta_before=round(luma_diff, 2),
        contrast_ratio_before=round(contrast_ratio, 3),
        explanation=[
            f"Shifted brightness by {corr.brightness:+.3f} (luma delta={luma_diff:+.1f}).",
            f"Adjusted contrast to {corr.contrast:.3f} and saturation to {corr.saturation:.3f}.",
            f"Adjusted temperature by {corr.temperature:+.3f} at intensity={k}.",
        ],
    )
