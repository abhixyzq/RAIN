"""Temporal Consistency Engine for Tracks, Masks, and Reframing Windows."""

from __future__ import annotations

import numpy as np

from rain.visual.schemas import ObjectTrack, ReframingCropFrame


def evaluate_track_consistency(track: ObjectTrack) -> dict[str, float]:
    """Measure step jitter, bounding-box area jump, and continuity without hiding lost tracks."""
    if len(track.frames) < 2:
        return {"jitter_px": 0.0, "max_area_jump_ratio": 0.0, "continuity_ratio": track.tracking_confidence.continuity_ratio}

    centers = [f.bbox.center for f in track.frames]
    areas = [f.bbox.area for f in track.frames]
    step_dists = [float(np.hypot(centers[i][0] - centers[i - 1][0], centers[i][1] - centers[i - 1][1])) for i in range(1, len(centers))]
    area_jumps = [abs(areas[i] - areas[i - 1]) / max(1.0, areas[i - 1]) for i in range(1, len(areas))]
    return {
        "jitter_px": round(float(np.std(step_dists)), 3),
        "max_area_jump_ratio": round(float(np.max(area_jumps)), 4),
        "continuity_ratio": track.tracking_confidence.continuity_ratio,
    }


def compute_mask_flicker(masks: list[np.ndarray]) -> float:
    """Measure mean frame-to-frame mask IoU instability (1 - mean_iou; 0.0 = perfectly stable)."""
    if len(masks) < 2:
        return 0.0
    instabilities: list[float] = []
    for i in range(1, len(masks)):
        a = masks[i - 1] > 127
        b = masks[i] > 127
        inter = float(np.logical_and(a, b).sum())
        union = float(np.logical_or(a, b).sum())
        iou = inter / union if union > 0 else 1.0
        instabilities.append(1.0 - iou)
    return round(float(np.mean(instabilities)), 4)


def smooth_crop_frames(frames: list[ReframingCropFrame], window: int = 5) -> list[ReframingCropFrame]:
    """Apply bounded moving-average smoothing to crop coordinates."""
    if len(frames) < window or window <= 1:
        return frames
    xs = np.array([f.x for f in frames], dtype=np.float32)
    ys = np.array([f.y for f in frames], dtype=np.float32)
    k = np.ones(window, dtype=np.float32) / float(window)
    sxs = np.convolve(xs, k, mode="same")
    sys = np.convolve(ys, k, mode="same")
    out: list[ReframingCropFrame] = []
    for i, f in enumerate(frames):
        out.append(
            f.model_copy(update={"x": max(0, int(round(float(sxs[i])))), "y": max(0, int(round(float(sys[i]))))})
        )
    return out
