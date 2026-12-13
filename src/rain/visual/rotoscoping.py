"""Non-Destructive Polygon Rotoscoping, Keyframe Interpolation & Mask Operations."""

from __future__ import annotations

import cv2
import numpy as np

from rain.visual.schemas import MaskKeyframe


def interpolate_polygon_keyframe(keyframes: list[MaskKeyframe], time_sec: float) -> MaskKeyframe:
    """Linearly interpolate polygon vertices, feather, and expansion between MaskKeyframes."""
    if not keyframes:
        raise ValueError("At least one MaskKeyframe is required.")
    ordered = sorted(keyframes, key=lambda k: k.time_sec)
    if time_sec <= ordered[0].time_sec:
        return ordered[0]
    if time_sec >= ordered[-1].time_sec:
        return ordered[-1]

    for i in range(len(ordered) - 1):
        a, b = ordered[i], ordered[i + 1]
        if a.time_sec <= time_sec <= b.time_sec:
            span = b.time_sec - a.time_sec
            u = (time_sec - a.time_sec) / span if span > 0 else 0.0
            if len(a.polygon_points) != len(b.polygon_points):
                return a if u < 0.5 else b
            pts = [
                [
                    round((1.0 - u) * pa[0] + u * pb[0], 2),
                    round((1.0 - u) * pa[1] + u * pb[1], 2),
                ]
                for pa, pb in zip(a.polygon_points, b.polygon_points)
            ]
            return MaskKeyframe(
                time_sec=round(time_sec, 4),
                polygon_points=pts,
                feather_px=round((1.0 - u) * a.feather_px + u * b.feather_px, 2),
                expand_px=round((1.0 - u) * a.expand_px + u * b.expand_px, 2),
                inverted=a.inverted,
            )
    return ordered[-1]


def rasterize_rotoscope_mask(kf: MaskKeyframe, width: int, height: int) -> np.ndarray:
    """Rasterize a MaskKeyframe into an 8-bit alpha mask with expand/contract, feather, and invert."""
    mask = np.zeros((height, width), dtype=np.uint8)
    if len(kf.polygon_points) >= 3:
        pts = np.array(kf.polygon_points, dtype=np.int32).reshape((-1, 1, 2))
        cv2.fillPoly(mask, [pts], 255)
    if abs(kf.expand_px) >= 1.0:
        ksize = max(3, int(abs(kf.expand_px) * 2) | 1)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
        if kf.expand_px > 0:
            mask = cv2.dilate(mask, kernel)
        else:
            mask = cv2.erode(mask, kernel)
    if kf.feather_px > 0:
        k = max(3, int(kf.feather_px * 2) | 1)
        mask = cv2.GaussianBlur(mask, (k, k), 0)
    if kf.inverted:
        mask = 255 - mask
    return mask


def combine_masks(mask_a: np.ndarray, mask_b: np.ndarray, mode: str = "union") -> np.ndarray:
    """Combine two single-channel masks (`union`, `intersect`, `subtract`)."""
    if mode == "union":
        return np.maximum(mask_a, mask_b)
    if mode == "intersect":
        return np.minimum(mask_a, mask_b)
    if mode == "subtract":
        return np.clip(mask_a.astype(np.int16) - mask_b.astype(np.int16), 0, 255).astype(np.uint8)
    raise ValueError(f"Unsupported mask combination mode: {mode}")
