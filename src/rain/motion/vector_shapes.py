"""Programmable Vector Shapes, Data Bars, SVG Export & Strict SVG Sanitization."""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, ImageDraw

from rain.core.security import validate_local_path
from rain.motion.schemas import ShapeLayer

_UNSAFE_SVG_RE = re.compile(
    r"(<\s*script|<!ENTITY|<!DOCTYPE|on\w+\s*=|javascript:|https?://|xlink:href\s*=\s*['\"]https?://)",
    re.IGNORECASE,
)


def sanitize_svg_content(svg_text: str) -> str:
    """Reject unsafe SVG scripts, XML entities, event handlers, and external URLs."""
    checked = svg_text.replace('xmlns="http://www.w3.org/2000/svg"', "").replace("xmlns='http://www.w3.org/2000/svg'", "")
    if _UNSAFE_SVG_RE.search(checked):
        raise ValueError("Unsafe SVG rejected: scripts, XML entities, or external references are prohibited.")
    return svg_text


def render_shape_layer_rgba(
    canvas: Image.Image,
    layer: ShapeLayer,
    *,
    x: float,
    y: float,
    scale_x: float,
    scale_y: float,
    opacity: float,
) -> None:
    """Render a vector ShapeLayer onto an RGBA canvas."""
    if opacity <= 0.01:
        return
    draw = ImageDraw.Draw(canvas, "RGBA")
    w = max(2.0, layer.width * scale_x)
    h = max(2.0, layer.height * scale_y)
    x0, y0 = int(round(x - w / 2.0)), int(round(y - h / 2.0))
    x1, y1 = int(round(x + w / 2.0)), int(round(y + h / 2.0))

    fr, fg, fb, fa = layer.style.fill_rgba
    fill = (fr, fg, fb, int(fa * opacity))
    sr, sg, sb, sa = layer.style.stroke_rgba
    stroke = (sr, sg, sb, int(sa * opacity)) if layer.style.stroke_width > 0 else None
    sw = layer.style.stroke_width

    st = layer.shape_type
    if st == "rect":
        draw.rectangle([x0, y0, x1, y1], fill=fill, outline=stroke, width=sw)
    elif st == "rounded_rect":
        draw.rounded_rectangle([x0, y0, x1, y1], radius=layer.style.corner_radius, fill=fill, outline=stroke, width=sw)
    elif st == "circle":
        rad = min(w, h) / 2.0
        draw.ellipse([int(x - rad), int(y - rad), int(x + rad), int(y + rad)], fill=fill, outline=stroke, width=sw)
    elif st == "ellipse":
        draw.ellipse([x0, y0, x1, y1], fill=fill, outline=stroke, width=sw)
    elif st == "line":
        draw.line([x0, int(y), x1, int(y)], fill=fill, width=max(2, sw or 4))
    elif st == "polygon" and len(layer.points) >= 3:
        pts = [(int(round(px + x)), int(round(py + y))) for px, py in layer.points]
        draw.polygon(pts, fill=fill, outline=stroke)
    elif st == "progress_bar":
        draw.rounded_rectangle([x0, y0, x1, y1], radius=max(4, int(h // 3)), fill=(40, 48, 60, int(200 * opacity)))
        px1 = int(round(x0 + w * max(0.0, min(1.0, layer.progress))))
        if px1 > x0 + 2:
            draw.rounded_rectangle([x0, y0, px1, y1], radius=max(4, int(h // 3)), fill=fill)


def export_shape_svg(layer: ShapeLayer, output_path: Path | str, *, width: int = 1920, height: int = 1080) -> Path:
    """Export a vector ShapeLayer to sanitized SVG."""
    out = validate_local_path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    r, g, b, a = layer.style.fill_rgba
    fill_hex = f"#{r:02x}{g:02x}{b:02x}"
    op = round((a / 255.0) * layer.opacity, 3)
    x0 = layer.x - layer.width / 2.0
    y0 = layer.y - layer.height / 2.0
    if layer.shape_type == "circle":
        body = f'<circle cx="{layer.x:.1f}" cy="{layer.y:.1f}" r="{min(layer.width, layer.height)/2:.1f}" fill="{fill_hex}" fill-opacity="{op}"/>'
    else:
        body = f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{layer.width:.1f}" height="{layer.height:.1f}" rx="{layer.style.corner_radius}" fill="{fill_hex}" fill-opacity="{op}"/>'
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">{body}</svg>\n'
    sanitize_svg_content(svg)
    out.write_text(svg, encoding="utf-8")
    return out
