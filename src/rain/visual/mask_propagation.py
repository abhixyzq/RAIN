"""Temporal Mask Propagation with Scene-Cut Detection."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from rain.core.security import validate_local_path
from rain.visual.schemas import SegmentationMask


def propagate_mask_optical_flow(
    video_path: Path | str,
    initial_mask_path: Path | str,
    output_dir: Path | str,
    *,
    asset_id: str,
    max_frames: int = 120,
    scene_cut_threshold: float = 45.0,
) -> list[SegmentationMask]:
    """Propagate a mask across frames via Farneback optical flow, stopping at scene cuts."""
    vpath = validate_local_path(video_path, must_exist=True)
    mpath = validate_local_path(initial_mask_path, must_exist=True)
    odir = validate_local_path(output_dir)
    odir.mkdir(parents=True, exist_ok=True)

    cur_mask = cv2.imread(str(mpath), cv2.IMREAD_GRAYSCALE)
    if cur_mask is None:
        raise ValueError(f"Invalid mask image: {mpath}")

    cap = cv2.VideoCapture(str(vpath))
    if not cap.isOpened():
        raise ValueError(f"Unable to open video: {vpath}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    ok, prev = cap.read()
    if not ok:
        cap.release()
        return []

    prev_gray = cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY)
    h, w = prev_gray.shape[:2]
    if cur_mask.shape[:2] != (h, w):
        cur_mask = cv2.resize(cur_mask, (w, h), interpolation=cv2.INTER_NEAREST)

    grid_x, grid_y = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    results: list[SegmentationMask] = []
    p0 = odir / "mask_0000.png"
    cv2.imwrite(str(p0), cur_mask)
    results.append(
        SegmentationMask(
            asset_id=asset_id,
            timestamp_sec=0.0,
            mask_path=str(p0),
            method="optical_flow_mask_propagation",
            is_ai_model=False,
            area_ratio=round(float(np.count_nonzero(cur_mask)) / float(h * w), 4),
            confidence=1.0,
        )
    )

    idx = 1
    try:
        while idx < max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            # Scene-cut guard: never propagate blindly across hard cuts
            if float(np.mean(np.abs(gray.astype(np.float32) - prev_gray.astype(np.float32)))) > scene_cut_threshold:
                break
            flow = cv2.calcOpticalFlowFarneback(prev_gray, gray, None, 0.5, 2, 13, 2, 5, 1.1, 0)
            map_x = grid_x - flow[..., 0]
            map_y = grid_y - flow[..., 1]
            warped = cv2.remap(cur_mask, map_x, map_y, interpolation=cv2.INTER_NEAREST, borderValue=0)
            out_m = odir / f"mask_{idx:04d}.png"
            cv2.imwrite(str(out_m), warped)
            area_r = float(np.count_nonzero(warped)) / float(h * w)
            results.append(
                SegmentationMask(
                    asset_id=asset_id,
                    timestamp_sec=round(idx / fps, 4),
                    mask_path=str(out_m),
                    method="optical_flow_mask_propagation",
                    is_ai_model=False,
                    area_ratio=round(area_r, 4),
                    confidence=0.8 if area_r > 0.005 else 0.1,
                )
            )
            cur_mask = warped
            prev_gray = gray
            idx += 1
    finally:
        cap.release()

    return results
