"""Depth Intelligence & Depth-Based Visual Effects (Distinguishes relative vs metric depth)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from rain.core.security import validate_local_path
from rain.visual.detector_registry import VisualModelRegistry
from rain.visual.schemas import DepthMap


def get_depth_capability_status() -> dict[str, object]:
    """Report real depth model status without claiming unverified AI depth."""
    reg = VisualModelRegistry()
    spec = reg.get_model("depth_anything_v2_small_onnx")
    return {
        "ai_depth_available": spec is not None and spec.status == "VERIFIED",
        "model_id": "depth_anything_v2_small_onnx",
        "status": spec.status if spec else "UNVERIFIED",
        "reason": spec.status_reason if spec else "Not registered",
        "is_metric": False,
    }


def apply_depth_blur_composite(
    frame_bgr: np.ndarray,
    relative_depth_u8: np.ndarray,
    *,
    focal_threshold: int = 128,
    blur_ksize: int = 25,
) -> np.ndarray:
    """Apply depth-based background blur using a provided relative depth map (255=near, 0=far)."""
    h, w = frame_bgr.shape[:2]
    d = cv2.resize(relative_depth_u8, (w, h), interpolation=cv2.INTER_LINEAR)
    fg_mask = np.clip((d.astype(np.float32) - (focal_threshold - 25)) / 50.0, 0.0, 1.0)[..., None]
    k = max(3, blur_ksize | 1)
    blurred = cv2.GaussianBlur(frame_bgr, (k, k), 0)
    out = frame_bgr.astype(np.float32) * fg_mask + blurred.astype(np.float32) * (1.0 - fg_mask)
    return np.clip(out, 0, 255).astype(np.uint8)


def save_relative_depth_preview(
    relative_depth_u8: np.ndarray,
    output_path: Path | str,
    *,
    asset_id: str,
    timestamp_sec: float,
    method: str,
    is_ai_model: bool = False,
) -> DepthMap:
    """Save a normalized relative depth visualization without fabricating metric units."""
    out = validate_local_path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    norm = cv2.normalize(relative_depth_u8, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    cv2.imwrite(str(out), norm)
    return DepthMap(
        asset_id=asset_id,
        timestamp_sec=round(timestamp_sec, 4),
        depth_path=str(out),
        is_metric=False,
        is_ai_model=is_ai_model,
        method=method,
        min_relative=0.0,
        max_relative=1.0,
    )
