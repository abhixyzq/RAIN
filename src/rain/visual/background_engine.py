"""Background Replacement, Blur, Desaturation & Foreground Compositing (Classical CV)."""

from __future__ import annotations

import cv2
import numpy as np


def composite_foreground_over_background(
    fg_bgr: np.ndarray,
    alpha_u8: np.ndarray,
    bg_bgr: np.ndarray,
    *,
    feather_px: int = 3,
) -> np.ndarray:
    """Alpha-composite foreground over a replacement background using a mask."""
    h, w = fg_bgr.shape[:2]
    bg_resized = cv2.resize(bg_bgr, (w, h), interpolation=cv2.INTER_LINEAR)
    alpha = alpha_u8.copy()
    if feather_px > 0:
        k = max(3, (feather_px * 2) | 1)
        alpha = cv2.GaussianBlur(alpha, (k, k), 0)
    a = (alpha.astype(np.float32) / 255.0)[..., None]
    out = fg_bgr.astype(np.float32) * a + bg_resized.astype(np.float32) * (1.0 - a)
    return np.clip(out, 0, 255).astype(np.uint8)


def apply_selective_background_effect(
    frame_bgr: np.ndarray,
    alpha_u8: np.ndarray,
    *,
    mode: str = "blur",
    blur_ksize: int = 25,
    darken_factor: float = 0.45,
) -> np.ndarray:
    """Keep foreground untouched while applying blur, desaturation, or darkening to background."""
    if mode == "blur":
        k = max(3, blur_ksize | 1)
        bg_mod = cv2.GaussianBlur(frame_bgr, (k, k), 0)
    elif mode == "desaturate":
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        bg_mod = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    elif mode == "darken":
        bg_mod = np.clip(frame_bgr.astype(np.float32) * darken_factor, 0, 255).astype(np.uint8)
    else:
        raise ValueError(f"Unsupported selective background mode: {mode}")
    return composite_foreground_over_background(frame_bgr, alpha_u8, bg_mod, feather_px=3)
