"""Mathematically validated Primary Color Correction (FFmpeg eq, colorbalance, hue)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ColorCorrectionParams(BaseModel):
    """Primary color correction parameters."""

    exposure: float = Field(default=0.0, ge=-2.0, le=2.0)
    brightness: float = Field(default=0.0, ge=-1.0, le=1.0)
    contrast: float = Field(default=1.0, ge=0.0, le=3.0)
    saturation: float = Field(default=1.0, ge=0.0, le=3.0)
    gamma: float = Field(default=1.0, ge=0.1, le=5.0)
    temperature: float = Field(default=0.0, ge=-1.0, le=1.0)  # -1 cool (blue) .. +1 warm (red/yellow)
    tint: float = Field(default=0.0, ge=-1.0, le=1.0)         # -1 green .. +1 magenta
    hue_deg: float = Field(default=0.0, ge=-180.0, le=180.0)


def build_color_correction_filters(params: ColorCorrectionParams) -> list[str]:
    """Compile ColorCorrectionParams into validated FFmpeg video filters."""
    filters: list[str] = []
    eff_bright = max(-1.0, min(1.0, params.brightness + (params.exposure * 0.25)))
    if (
        abs(eff_bright) > 1e-4
        or abs(params.contrast - 1.0) > 1e-4
        or abs(params.saturation - 1.0) > 1e-4
        or abs(params.gamma - 1.0) > 1e-4
    ):
        filters.append(
            f"eq=brightness={eff_bright:.4f}:contrast={params.contrast:.4f}"
            f":saturation={params.saturation:.4f}:gamma={params.gamma:.4f}"
        )

    if abs(params.temperature) > 1e-4 or abs(params.tint) > 1e-4:
        rs = max(-1.0, min(1.0, params.temperature * 0.35 + params.tint * 0.15))
        gs = max(-1.0, min(1.0, -params.tint * 0.30))
        bs = max(-1.0, min(1.0, -params.temperature * 0.35 + params.tint * 0.15))
        filters.append(f"colorbalance=rm={rs:.4f}:gm={gs:.4f}:bm={bs:.4f}")

    if abs(params.hue_deg) > 1e-4:
        filters.append(f"hue=h={params.hue_deg:.2f}")

    return filters
