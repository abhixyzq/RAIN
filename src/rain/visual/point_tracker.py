"""Lucas-Kanade Optical Flow Point & Feature Tracking + Keyframe Conversion."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from rain.core.security import validate_local_path
from rain.edit.keyframes import add_keyframe
from rain.timeline.models import Effect
from rain.visual.schemas import TrackingPoint


def track_points_lk(
    video_path: Path | str,
    *,
    asset_id: str,
    seed_points: list[tuple[float, float]] | None = None,
    max_points: int = 12,
    max_frames: int = 300,
    smooth_window: int = 3,
) -> list[TrackingPoint]:
    """Track 2D feature points using pyramidal Lucas-Kanade optical flow with FB check."""
    vpath = validate_local_path(video_path, must_exist=True)
    cap = cv2.VideoCapture(str(vpath))
    if not cap.isOpened():
        raise ValueError(f"Unable to open video for point tracking: {vpath}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    ok, first = cap.read()
    if not ok:
        cap.release()
        return []

    prev_gray = cv2.cvtColor(first, cv2.COLOR_BGR2GRAY)
    if seed_points:
        p0 = np.array([[float(x), float(y)] for x, y in seed_points], dtype=np.float32).reshape(-1, 1, 2)
    else:
        p0 = cv2.goodFeaturesToTrack(prev_gray, maxCorners=max_points, qualityLevel=0.05, minDistance=12, blockSize=7)
        if p0 is None:
            cap.release()
            return []

    n_pts = len(p0)
    trajs: list[TrackingPoint] = [
        TrackingPoint(
            point_id=f"pt_{i:02d}",
            asset_id=asset_id,
            timestamps_sec=[0.0],
            x_coords=[round(float(p0[i, 0, 0]), 2)],
            y_coords=[round(float(p0[i, 0, 1]), 2)],
            confidences=[1.0],
        )
        for i in range(n_pts)
    ]
    alive = [True] * n_pts
    lk_params = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 20, 0.03))

    frame_idx = 1
    try:
        while frame_idx < max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            ts = round(frame_idx / fps, 4)

            p1, st, _ = cv2.calcOpticalFlowPyrLK(prev_gray, gray, p0, None, **lk_params)
            p0_back, st_back, _ = cv2.calcOpticalFlowPyrLK(gray, prev_gray, p1, None, **lk_params)
            fb_err = np.linalg.norm(p0.reshape(-1, 2) - p0_back.reshape(-1, 2), axis=1)

            for i in range(n_pts):
                if not alive[i]:
                    continue
                if st[i, 0] == 1 and st_back[i, 0] == 1 and fb_err[i] < 2.5:
                    nx, ny = float(p1[i, 0, 0]), float(p1[i, 0, 1])
                    trajs[i].timestamps_sec.append(ts)
                    trajs[i].x_coords.append(round(nx, 2))
                    trajs[i].y_coords.append(round(ny, 2))
                    trajs[i].confidences.append(round(max(0.1, 1.0 - float(fb_err[i]) / 3.0), 3))
                    p0[i, 0, 0], p0[i, 0, 1] = nx, ny
                else:
                    alive[i] = False
                    trajs[i].lost_after_sec = ts

            prev_gray = gray
            frame_idx += 1
    finally:
        cap.release()

    if smooth_window > 1:
        for tp in trajs:
            if len(tp.x_coords) >= smooth_window:
                k = np.ones(smooth_window) / smooth_window
                tp.x_coords = [round(float(v), 2) for v in np.convolve(tp.x_coords, k, mode="same")]
                tp.y_coords = [round(float(v), 2) for v in np.convolve(tp.y_coords, k, mode="same")]

    return trajs


def point_track_to_keyframes(point: TrackingPoint, effect: Effect, *, sample_step: int = 5) -> int:
    """Convert a tracked 2D point trajectory into `x` and `y` Effect keyframes."""
    added = 0
    for i in range(0, len(point.timestamps_sec), max(1, sample_step)):
        t = point.timestamps_sec[i]
        add_keyframe(effect, "x", t, point.x_coords[i], interpolation="linear")
        add_keyframe(effect, "y", t, point.y_coords[i], interpolation="linear")
        added += 2
    return added
