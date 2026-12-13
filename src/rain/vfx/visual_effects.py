"""Executable Visual Effects Filters (Glow, Bloom, Blur, Vignette, Film Grain, Chromatic Aberration, Pixelate)."""

from __future__ import annotations

import cv2
import numpy as np


def apply_vfx_effect(frame_bgr: np.ndarray, effect_type: str, *, intensity: float = 0.5, seed: int = 42) -> np.ndarray:
    """Apply an artistic, deterministic VFX effect to a BGR frame (no physical simulation claims)."""
    h, w = frame_bgr.shape[:2]
    it = max(0.0, min(2.0, float(intensity)))

    et = effect_type.lower()
    if et in {"glow", "bloom"}:
        k = max(3, int(round(15 + 24 * it)) | 1)
        blur = cv2.GaussianBlur(frame_bgr, (k, k), 0)
        return np.clip(frame_bgr.astype(np.float32) + blur.astype(np.float32) * (0.45 * it), 0, 255).astype(np.uint8)

    if et in {"gaussian_blur", "blur"}:
        k = max(3, int(round(5 + 26 * it)) | 1)
        return cv2.GaussianBlur(frame_bgr, (k, k), 0)

    if et == "vignette":
        yy, xx = np.ogrid[:h, :w]
        cx, cy = w / 2.0, h / 2.0
        dist = np.sqrt(((xx - cx) / max(1.0, cx)) ** 2 + ((yy - cy) / max(1.0, cy)) ** 2)
        mask = np.clip(1.0 - (dist ** 2) * (0.45 * it), 0.15, 1.0)[..., None]
        return np.clip(frame_bgr.astype(np.float32) * mask, 0, 255).astype(np.uint8)

    if et in {"film_grain", "filmgrain"}:
        rng = np.random.default_rng(seed)
        noise = rng.normal(0.0, 14.0 * it, frame_bgr.shape).astype(np.float32)
        return np.clip(frame_bgr.astype(np.float32) + noise, 0, 255).astype(np.uint8)

    if et in {"chromatic_aberration", "chromaticaberration"}:
        shift = max(1, int(round(4 * it)))
        b, g, r = cv2.split(frame_bgr)
        r_s = np.roll(r, shift, axis=1)
        b_s = np.roll(b, -shift, axis=1)
        return cv2.merge([b_s, g, r_s])

    if et in {"pixelate", "mosaic"}:
        bs = max(2, int(round(12 * it)))
        small = cv2.resize(frame_bgr, (max(1, w // bs), max(1, h // bs)), interpolation=cv2.INTER_NEAREST)
        return cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)

    if et == "distortion":
        yy, xx = np.meshgrid(np.arange(h, dtype=np.float32), np.arange(w, dtype=np.float32), indexing="ij")
        dx = (6.0 * it) * np.sin(2.0 * np.pi * yy / 60.0)
        return cv2.remap(frame_bgr, xx + dx, yy, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    raise ValueError(f"Unsupported VFX effect: {effect_type}")
