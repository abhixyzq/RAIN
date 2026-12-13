"""Typography & Grapheme-Cluster-Safe Kinetic Text Rendering (English, Hindi, Hinglish)."""

from __future__ import annotations

import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features

from rain.edit.text_overlay import resolve_system_font
from rain.motion.schemas import TextLayer


def is_harfbuzz_raqm_available() -> bool:
    """Report honestly whether Pillow libraqm/HarfBuzz complex-script shaping is installed."""
    return bool(features.check("raqm"))


def split_grapheme_clusters(text: str) -> list[str]:
    """Split text into user-perceived clusters without breaking Devanagari virama/matra conjuncts."""
    clusters: list[str] = []
    cur = ""
    join_next = False
    for ch in text:
        cat = unicodedata.category(ch)
        if not cur:
            cur = ch
        elif join_next or cat in {"Mn", "Mc", "Cf"}:
            cur += ch
        else:
            clusters.append(cur)
            cur = ch
        join_next = (ch == "\u094d")  # Devanagari Virama (Halant) binds following consonant
    if cur:
        clusters.append(cur)
    return clusters


def compute_kinetic_text_slice(layer: TextLayer, local_time_sec: float) -> tuple[str, float, float, float]:
    """Compute visible text, alpha multiplier, y-offset px, and scale multiplier for kinetic mode."""
    u = max(0.0, min(1.0, local_time_sec / max(0.05, layer.kinetic_duration_sec)))
    mode = layer.kinetic_mode
    if mode == "typewriter":
        clusters = split_grapheme_clusters(layer.text)
        n = max(1, int(round(u * len(clusters))))
        return "".join(clusters[:n]), 1.0, 0.0, 1.0
    if mode == "word_by_word":
        words = layer.text.split(" ")
        n = max(1, int(round(u * len(words))))
        return " ".join(words[:n]), 1.0, 0.0, 1.0
    if mode == "slide_up":
        e = 1.0 - (1.0 - u) ** 3
        return layer.text, e, (1.0 - e) * 45.0, 1.0
    if mode == "scale_pop":
        e = 1.0 - (1.0 - u) ** 3
        return layer.text, e, 0.0, 0.65 + 0.35 * e
    if mode == "fade":
        return layer.text, u, 0.0, 1.0
    return layer.text, 1.0, 0.0, 1.0


def render_text_layer_rgba(
    canvas: Image.Image,
    layer: TextLayer,
    *,
    x: float,
    y: float,
    scale_x: float,
    opacity: float,
    local_time_sec: float,
) -> None:
    """Draw a TextLayer onto an RGBA canvas with outline, shadow, and optional box."""
    vis_text, k_alpha, dy, k_scale = compute_kinetic_text_slice(layer, local_time_sec)
    eff_alpha = max(0.0, min(1.0, opacity * k_alpha))
    if eff_alpha <= 0.01 or not vis_text:
        return

    font_size = max(10, int(round(layer.style.font_size * scale_x * k_scale)))
    font_path = layer.style.font_family or resolve_system_font(vis_text)
    try:
        font = ImageFont.truetype(font_path, font_size) if font_path else ImageFont.load_default()
    except Exception:
        font = ImageFont.load_default()

    draw = ImageDraw.Draw(canvas, "RGBA")
    px, py = int(round(x)), int(round(y + dy))
    bbox = draw.textbbox((px, py), vis_text, font=font, anchor="mm")

    if layer.style.box_bg_rgba is not None:
        br, bg, bb, ba = layer.style.box_bg_rgba
        pad = 16
        draw.rounded_rectangle(
            [bbox[0] - pad, bbox[1] - pad // 2, bbox[2] + pad, bbox[3] + pad // 2],
            radius=10,
            fill=(br, bg, bb, int(ba * eff_alpha)),
        )

    sx, sy = layer.style.shadow_offset
    if sx != 0 or sy != 0:
        draw.text((px + sx, py + sy), vis_text, font=font, fill=(0, 0, 0, int(180 * eff_alpha)), anchor="mm")

    r, g, b, a = layer.style.color_rgba
    or_, og, ob, oa = layer.style.outline_color_rgba
    draw.text(
        (px, py),
        vis_text,
        font=font,
        fill=(r, g, b, int(a * eff_alpha)),
        anchor="mm",
        stroke_width=layer.style.outline_width,
        stroke_fill=(or_, og, ob, int(oa * eff_alpha)),
    )
