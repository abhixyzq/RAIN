"""Basic Text & Title Overlays (English & Hindi Unicode via FFmpeg drawtext)."""

from __future__ import annotations

import platform
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from rain.core.security import sanitize_filter_param

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

_POSITION_EXPRS: dict[str, tuple[str, str]] = {
    "top_left": ("40", "40"),
    "top_center": ("(w-text_w)/2", "40"),
    "center": ("(w-text_w)/2", "(h-text_h)/2"),
    "bottom_center": ("(w-text_w)/2", "h-text_h-60"),
    "bottom_left": ("40", "h-text_h-60"),
}


class TextOverlayParams(BaseModel):
    """Validated parameters for a static or keyframed text overlay."""

    text: str
    font_size: int = Field(default=42, ge=12, le=200)
    color: str = "white"
    position: Literal["top_left", "top_center", "center", "bottom_center", "bottom_left"] = "bottom_center"
    box: bool = True
    box_color: str = "black@0.55"
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    start_seconds: float | None = None
    end_seconds: float | None = None


def resolve_system_font(text: str) -> str | None:
    """Select an appropriate installed system font (supports Devanagari/Hindi via Nirmala.ttc)."""
    needs_devanagari = bool(_DEVANAGARI_RE.search(text))
    if platform.system() == "Windows":
        candidates = (
            [r"C:\Windows\Fonts\Nirmala.ttc", r"C:\Windows\Fonts\mangal.ttf"]
            if needs_devanagari
            else [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf"]
        )
    else:
        candidates = ["/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for c in candidates:
        if Path(c).is_file():
            return c
    return None


def _escape_drawtext_text(raw: str) -> str:
    safe = sanitize_filter_param(raw)
    return safe.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def _escape_drawtext_path(path_str: str) -> str:
    return path_str.replace("\\", "/").replace(":", "\\:")


def build_drawtext_filter(params: TextOverlayParams) -> str:
    """Build a safe, Unicode-aware FFmpeg `drawtext` filter string."""
    escaped_text = _escape_drawtext_text(params.text)
    x_expr, y_expr = _POSITION_EXPRS.get(params.position, _POSITION_EXPRS["bottom_center"])
    font_path = resolve_system_font(params.text)

    parts = [f"text='{escaped_text}'", f"fontsize={params.font_size}", f"fontcolor={params.color}@{params.opacity:.2f}"]
    if font_path:
        parts.append(f"fontfile='{_escape_drawtext_path(font_path)}'")
    parts.extend([f"x={x_expr}", f"y={y_expr}"])
    if params.box:
        parts.extend(["box=1", f"boxcolor={params.box_color}", "boxborderw=12"])
    if params.start_seconds is not None and params.end_seconds is not None:
        parts.append(f"enable='between(t,{params.start_seconds:.3f},{params.end_seconds:.3f})'")
    return "drawtext=" + ":".join(parts)
