"""Bounded Deterministic Procedural Particle System."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from rain.motion.schemas import ParticleEmitter


def render_particles_rgba(
    canvas: Image.Image,
    emitter: ParticleEmitter,
    *,
    time_sec: float,
    comp_width: int,
    comp_height: int,
    opacity: float,
) -> None:
    """Render deterministic seeded particles (`dust`, `sparks`, `confetti`, `light_orbs`)."""
    if opacity <= 0.01:
        return
    rng = np.random.default_rng(emitter.seed)
    n = min(500, emitter.max_particles)
    x0 = rng.uniform(0.0, comp_width, n)
    y0 = rng.uniform(0.0, comp_height, n)
    vx = rng.normal(0.0, 28.0 if emitter.particle_style == "sparks" else 14.0, n)
    vy = rng.normal(-22.0, 18.0, n)
    sizes = rng.uniform(2.5, 9.0 if emitter.particle_style == "light_orbs" else 5.5, n)
    phases = rng.uniform(0.0, 2.0 * np.pi, n)

    draw = ImageDraw.Draw(canvas, "RGBA")
    r, g, b, a = emitter.color_rgba
    for i in range(n):
        px = (x0[i] + vx[i] * time_sec + 18.0 * np.sin(time_sec * 1.3 + phases[i])) % comp_width
        py = (y0[i] + vy[i] * time_sec + 0.5 * emitter.gravity * (time_sec ** 2) * 0.2) % comp_height
        pulse = 0.5 + 0.5 * np.sin(time_sec * 2.2 + phases[i])
        pa = int(a * opacity * pulse)
        rad = float(sizes[i])
        if emitter.particle_style == "confetti":
            draw.rectangle([int(px - rad), int(py - rad * 0.6), int(px + rad), int(py + rad * 0.6)], fill=(r, g, b, pa))
        else:
            draw.ellipse([int(px - rad), int(py - rad), int(px + rad), int(py + rad)], fill=(r, g, b, pa))
