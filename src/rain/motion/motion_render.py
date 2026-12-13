"""Motion Composition Renderer (MP4, Transparent MOV, PNG Sequence) & Targeted Revisions."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter

from rain.audio.schemas import BeatEvent
from rain.core.security import validate_local_path
from rain.media.ffmpeg import FfmpegRunner
from rain.motion.animation_engine import resolve_layer_world_transform, validate_layer_hierarchy
from rain.motion.audio_reactive import compute_beat_pulse
from rain.motion.particles import render_particles_rgba
from rain.motion.procedural_animation import evaluate_safe_expression
from rain.motion.schemas import (
    ImageLayer,
    MotionComposition,
    MotionRenderResult,
    ParticleEmitter,
    RenderSpecification,
    ShapeLayer,
    TextLayer,
)
from rain.motion.typography import render_text_layer_rgba
from rain.motion.vector_shapes import render_shape_layer_rgba


def _apply_layer_effects_rgba(img: Image.Image, layer_effects: list) -> Image.Image:
    out = img
    for eff in layer_effects:
        if not eff.enabled:
            continue
        if eff.effect_type in {"glow", "gaussian_blur"}:
            rad = max(1.0, 6.0 * eff.intensity)
            blurred = out.filter(ImageFilter.GaussianBlur(radius=rad))
            if eff.effect_type == "glow":
                arr_o = np.asarray(out, dtype=np.float32)
                arr_b = np.asarray(blurred, dtype=np.float32)
                out = Image.fromarray(np.clip(arr_o + arr_b * 0.55 * eff.intensity, 0, 255).astype(np.uint8), "RGBA")
            else:
                out = blurred
        elif eff.effect_type == "pixelate":
            w, h = out.size
            bs = max(4, int(16 * eff.intensity))
            small = out.resize((max(1, w // bs), max(1, h // bs)), Image.NEAREST)
            out = small.resize((w, h), Image.NEAREST)
    return out


def render_composition_frame(
    comp: MotionComposition,
    time_sec: float,
    *,
    beats: list[BeatEvent] | None = None,
) -> Image.Image:
    """Render a single RGBA frame of `comp` at `time_sec`."""
    errs = validate_layer_hierarchy(comp.layers)
    if errs:
        raise ValueError("; ".join(errs))

    bg = (0, 0, 0, 0) if comp.transparent_bg else comp.background_rgba
    base = Image.new("RGBA", (comp.width, comp.height), bg)
    by_id = {l.layer_id: l for l in comp.layers}
    pulse = compute_beat_pulse(time_sec, beats or [])

    for layer in sorted(comp.layers, key=lambda l: l.order):
        if not layer.visible:
            continue
        if time_sec < layer.start_sec or (layer.end_sec is not None and time_sec > layer.end_sec):
            continue

        tr = resolve_layer_world_transform(layer, by_id, time_sec)
        for ex in layer.expressions:
            if ex.property_name in tr:
                tr[ex.property_name] = evaluate_safe_expression(ex.expression, t=time_sec, seed=ex.seed)

        if "audio_reactive" in layer.name.lower() or layer.z_depth > 0.0:
            tr["scale_x"] *= 1.0 + 0.12 * pulse
            tr["scale_y"] *= 1.0 + 0.12 * pulse

        layer_canvas = Image.new("RGBA", (comp.width, comp.height), (0, 0, 0, 0))
        local_t = time_sec - layer.start_sec

        if isinstance(layer, TextLayer):
            render_text_layer_rgba(
                layer_canvas,
                layer,
                x=tr["x"],
                y=tr["y"],
                scale_x=tr["scale_x"],
                opacity=tr["opacity"],
                local_time_sec=local_t,
            )
        elif isinstance(layer, ShapeLayer):
            render_shape_layer_rgba(
                layer_canvas,
                layer,
                x=tr["x"],
                y=tr["y"],
                scale_x=tr["scale_x"],
                scale_y=tr["scale_y"],
                opacity=tr["opacity"],
            )
        elif isinstance(layer, ParticleEmitter):
            render_particles_rgba(
                layer_canvas,
                layer,
                time_sec=local_t,
                comp_width=comp.width,
                comp_height=comp.height,
                opacity=tr["opacity"],
            )
        elif isinstance(layer, ImageLayer):
            ip = validate_local_path(layer.image_path, must_exist=True)
            im = Image.open(ip).convert("RGBA")
            tw = max(4, int(round(layer.target_width * tr["scale_x"])))
            th = max(4, int(round(layer.target_height * tr["scale_y"])))
            im = im.resize((tw, th), Image.LANCZOS)
            if tr["opacity"] < 0.99:
                r, g, b, a = im.split()
                a = a.point(lambda p: int(p * tr["opacity"]))
                im = Image.merge("RGBA", (r, g, b, a))
            layer_canvas.alpha_composite(im, (int(round(tr["x"] - tw / 2)), int(round(tr["y"] - th / 2))))

        if layer.effects:
            layer_canvas = _apply_layer_effects_rgba(layer_canvas, layer.effects)

        base.alpha_composite(layer_canvas)

    return base


def render_motion_composition(
    comp: MotionComposition,
    spec: RenderSpecification,
    *,
    beats: list[BeatEvent] | None = None,
    runner: FfmpegRunner | None = None,
) -> MotionRenderResult:
    """Render a MotionComposition to MP4, transparent RGBA MOV, or PNG sequence."""
    out_p = validate_local_path(spec.output_path)
    t0 = time.perf_counter()
    n_frames = max(1, int(round(comp.duration_seconds * comp.fps)))
    r = runner or FfmpegRunner()

    if spec.format == "png_sequence":
        out_p.mkdir(parents=True, exist_ok=True)
        for idx in range(n_frames):
            fr = render_composition_frame(comp, idx / comp.fps, beats=beats)
            fr.save(out_p / f"frame_{idx:04d}.png")
        return MotionRenderResult(
            output_path=str(out_p),
            width=comp.width,
            height=comp.height,
            fps=comp.fps,
            duration_seconds=comp.duration_seconds,
            frames_rendered=n_frames,
            render_time_seconds=round(time.perf_counter() - t0, 3),
            has_alpha=comp.transparent_bg,
        )

    out_p.parent.mkdir(parents=True, exist_ok=True)
    if spec.format == "mov_alpha":
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            for idx in range(n_frames):
                fr = render_composition_frame(comp, idx / comp.fps, beats=beats)
                fr.save(tdp / f"f_{idx:04d}.png")
            r.run_ffmpeg(
                ["-y", "-framerate", str(comp.fps), "-i", str(tdp / "f_%04d.png"), "-c:v", "png", "-pix_fmt", "rgba", str(out_p)],
                output_path=out_p,
                timeout=120.0,
            )
        return MotionRenderResult(
            output_path=str(out_p),
            width=comp.width,
            height=comp.height,
            fps=comp.fps,
            duration_seconds=comp.duration_seconds,
            frames_rendered=n_frames,
            render_time_seconds=round(time.perf_counter() - t0, 3),
            has_alpha=True,
        )

    # MP4 via raw RGBA/BGR pipe or OpenCV -> QSV/libx264 transcode
    with tempfile.TemporaryDirectory() as td:
        raw_mp4 = Path(td) / "raw.mp4"
        writer = cv2.VideoWriter(str(raw_mp4), cv2.VideoWriter_fourcc(*"mp4v"), comp.fps, (comp.width, comp.height))
        try:
            for idx in range(n_frames):
                fr = render_composition_frame(comp, idx / comp.fps, beats=beats).convert("RGB")
                bgr = cv2.cvtColor(np.asarray(fr), cv2.COLOR_RGB2BGR)
                writer.write(bgr)
        finally:
            writer.release()

        enc = "h264_qsv" if spec.use_qsv else "libx264"
        try:
            r.run_ffmpeg(["-y", "-i", str(raw_mp4), "-c:v", enc, "-pix_fmt", "yuv420p", str(out_p)], output_path=out_p, timeout=120.0)
        except Exception:
            r.run_ffmpeg(["-y", "-i", str(raw_mp4), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out_p)], output_path=out_p, timeout=120.0)

    return MotionRenderResult(
        output_path=str(out_p),
        width=comp.width,
        height=comp.height,
        fps=comp.fps,
        duration_seconds=comp.duration_seconds,
        frames_rendered=n_frames,
        render_time_seconds=round(time.perf_counter() - t0, 3),
        has_alpha=False,
    )


def apply_motion_revision(comp: MotionComposition, prompt: str) -> list[str]:
    """Apply targeted prompt-based revisions while preserving locked layers."""
    low = prompt.lower()
    changes: list[str] = []
    for layer in comp.layers:
        if layer.locked:
            continue
        if isinstance(layer, TextLayer):
            if "warm gold" in low or "gold" in low:
                layer.style.color_rgba = (245, 200, 66, 255)
                changes.append(f"Updated '{layer.name}' color to warm gold.")
            if "slower" in low and "title" in low:
                layer.kinetic_duration_sec = round(layer.kinetic_duration_sec * 1.5, 2)
                changes.append(f"Slowed '{layer.name}' kinetic reveal to {layer.kinetic_duration_sec}s.")
        if "reduce" in low and "glow" in low:
            for eff in layer.effects:
                if eff.effect_type == "glow":
                    eff.intensity = round(max(0.1, eff.intensity * 0.4), 2)
                    changes.append(f"Reduced glow intensity on '{layer.name}' to {eff.intensity}.")
        if "remove" in low and "particle" in low and isinstance(layer, ParticleEmitter):
            layer.visible = False
            changes.append(f"Hid particle layer '{layer.name}'.")
        if "move" in low and "upward" in low and isinstance(layer, ImageLayer):
            layer.y = max(40.0, layer.y - 120.0)
            changes.append(f"Moved '{layer.name}' upward to y={layer.y}.")
    return changes
