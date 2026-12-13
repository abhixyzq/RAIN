"""Layered Compositing, Blend Modes, Picture-in-Picture, and Aspect Ratio Framing."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ASPECT_PRESETS: dict[str, tuple[int, int]] = {
    "16:9": (1920, 1080),
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "21:9": (2560, 1080),
    "4:5": (1080, 1350),
}

SUPPORTED_BLEND_MODES: set[str] = {
    "normal",
    "multiply",
    "screen",
    "overlay",
    "addition",
    "darken",
    "lighten",
}


class FramingSpec(BaseModel):
    """Aspect-ratio framing configuration without unintentional distortion."""

    target_width: int = Field(default=1920, gt=0)
    target_height: int = Field(default=1080, gt=0)
    mode: Literal["fit", "fill"] = "fit"


def build_framing_filters(spec: FramingSpec) -> list[str]:
    w, h = spec.target_width, spec.target_height
    if spec.mode == "fill":
        return [
            f"scale={w}:{h}:force_original_aspect_ratio=increase",
            f"crop={w}:{h}",
            "setsar=1",
        ]
    return [
        f"scale={w}:{h}:force_original_aspect_ratio=decrease",
        f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2",
        "setsar=1",
    ]


def build_pip_overlay_filter(
    *,
    x_expr: str = "W-w-32",
    y_expr: str = "32",
    pip_width: int = 320,
    opacity: float = 1.0,
) -> tuple[str, str]:
    """Return (overlay_prep_filter, overlay_combine_filter) for PiP / alpha image overlay."""
    prep = f"scale={pip_width}:-2,format=rgba,colorchannelmixer=aa={opacity:.3f}"
    combine = f"overlay=x={x_expr}:y={y_expr}:format=auto"
    return prep, combine


def build_blend_filter(mode: str, *, opacity: float = 1.0) -> str:
    m = mode.lower()
    if m not in SUPPORTED_BLEND_MODES:
        raise ValueError(f"Unsupported blend mode '{mode}'. Supported: {sorted(SUPPORTED_BLEND_MODES)}")
    return f"blend=all_mode={m}:all_opacity={opacity:.3f}"
