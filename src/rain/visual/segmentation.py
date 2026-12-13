"""Classical Segmentation Engine (GrabCut & Chroma-Key; never claims to be SAM 2)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from rain.core.security import validate_local_path
from rain.visual.schemas import BoundingBox, SegmentationMask


def segment_grabcut(
    frame_bgr: np.ndarray,
    *,
    asset_id: str,
    timestamp_sec: float,
    output_mask_path: Path | str,
    bbox: BoundingBox | None = None,
    fg_points: list[tuple[int, int]] | None = None,
    bg_points: list[tuple[int, int]] | None = None,
    iterations: int = 3,
) -> SegmentationMask:
    """Segment foreground using OpenCV GrabCut (classical CV, not AI semantic segmentation)."""
    out_path = validate_local_path(output_mask_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    h, w = frame_bgr.shape[:2]

    mask = np.zeros((h, w), np.uint8)
    bgd_model = np.zeros((1, 65), np.float64)
    fgd_model = np.zeros((1, 65), np.float64)

    if bbox is not None:
        rx = max(1, min(w - 2, int(bbox.x)))
        ry = max(1, min(h - 2, int(bbox.y)))
        rw = max(2, min(w - rx - 1, int(bbox.width)))
        rh = max(2, min(h - ry - 1, int(bbox.height)))
        cv2.grabCut(frame_bgr, mask, (rx, ry, rw, rh), bgd_model, fgd_model, iterations, cv2.GC_INIT_WITH_RECT)
    else:
        mask[:] = cv2.GC_PR_BGD

    if fg_points or bg_points:
        for px, py in fg_points or []:
            if 0 <= px < w and 0 <= py < h:
                cv2.circle(mask, (int(px), int(py)), 6, int(cv2.GC_FGD), -1)
        for px, py in bg_points or []:
            if 0 <= px < w and 0 <= py < h:
                cv2.circle(mask, (int(px), int(py)), 6, int(cv2.GC_BGD), -1)
        cv2.grabCut(frame_bgr, mask, None, bgd_model, fgd_model, iterations, cv2.GC_INIT_WITH_MASK)

    bin_mask = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype(np.uint8)
    cv2.imwrite(str(out_path), bin_mask)
    area_r = float(np.count_nonzero(bin_mask)) / float(max(1, h * w))
    return SegmentationMask(
        asset_id=asset_id,
        timestamp_sec=round(timestamp_sec, 4),
        mask_path=str(out_path),
        label="foreground",
        method="opencv_grabcut_classical",
        is_ai_model=False,
        area_ratio=round(area_r, 4),
        confidence=0.75 if area_r > 0.01 else 0.25,
    )


def segment_chromakey(
    frame_bgr: np.ndarray,
    *,
    asset_id: str,
    timestamp_sec: float,
    output_mask_path: Path | str,
    hsv_lower: tuple[int, int, int] = (35, 60, 50),
    hsv_upper: tuple[int, int, int] = (85, 255, 255),
) -> SegmentationMask:
    """Classical HSV chroma-key foreground mask (1 - keyed background)."""
    out_path = validate_local_path(output_mask_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    h, w = frame_bgr.shape[:2]
    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    bg_key = cv2.inRange(hsv, np.array(hsv_lower, np.uint8), np.array(hsv_upper, np.uint8))
    fg_mask = cv2.bitwise_not(bg_key)
    cv2.imwrite(str(out_path), fg_mask)
    area_r = float(np.count_nonzero(fg_mask)) / float(max(1, h * w))
    return SegmentationMask(
        asset_id=asset_id,
        timestamp_sec=round(timestamp_sec, 4),
        mask_path=str(out_path),
        label="chromakey_foreground",
        method="opencv_hsv_chromakey",
        is_ai_model=False,
        area_ratio=round(area_r, 4),
        confidence=0.85,
    )
