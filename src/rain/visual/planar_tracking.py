"""Planar Surface Tracking via ORB + RANSAC Homography (Never falls back silently to 2D translation)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from rain.core.security import validate_local_path
from rain.visual.schemas import PlanarFramePose, PlanarTrackResult


def track_planar_surface(
    video_path: Path | str,
    *,
    asset_id: str,
    initial_quad: list[list[float]],
    max_frames: int = 240,
) -> PlanarTrackResult:
    """Track a 4-point planar surface across frames using ORB descriptors and RANSAC homography."""
    if len(initial_quad) != 4:
        raise ValueError("initial_quad must contain exactly 4 [x, y] corner points.")
    vpath = validate_local_path(video_path, must_exist=True)
    cap = cv2.VideoCapture(str(vpath))
    if not ok_open(cap):
        raise ValueError(f"Unable to open video for planar tracking: {vpath}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    ok, ref_frame = cap.read()
    if not ok:
        cap.release()
        return PlanarTrackResult(asset_id=asset_id, poses=[], mean_inlier_ratio=0.0, limitations=["Empty video."])

    ref_gray = cv2.cvtColor(ref_frame, cv2.COLOR_BGR2GRAY)
    orb = cv2.ORB_create(nfeatures=1200)
    kp0, des0 = orb.detectAndCompute(ref_gray, None)
    if des0 is None or len(kp0) < 8:
        cap.release()
        return PlanarTrackResult(
            asset_id=asset_id,
            poses=[],
            mean_inlier_ratio=0.0,
            limitations=["Insufficient texture/features on reference frame for planar homography."],
        )

    matcher = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    quad_arr = np.array(initial_quad, dtype=np.float32).reshape(-1, 1, 2)
    poses: list[PlanarFramePose] = [
        PlanarFramePose(
            timestamp_sec=0.0,
            frame_index=0,
            corner_pins=[[round(float(p[0]), 2), round(float(p[1]), 2)] for p in initial_quad],
            homography_3x3=np.eye(3, dtype=float).tolist(),
            inlier_ratio=1.0,
            visible=True,
        )
    ]

    frame_idx = 1
    try:
        while frame_idx < max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            kp1, des1 = orb.detectAndCompute(gray, None)
            ts = round(frame_idx / fps, 4)

            if des1 is None or len(kp1) < 8:
                poses.append(
                    PlanarFramePose(
                        timestamp_sec=ts,
                        frame_index=frame_idx,
                        corner_pins=poses[-1].corner_pins,
                        homography_3x3=poses[-1].homography_3x3,
                        inlier_ratio=0.0,
                        visible=False,
                    )
                )
                frame_idx += 1
                continue

            matches = sorted(matcher.match(des0, des1), key=lambda m: m.distance)[:120]
            if len(matches) < 8:
                poses.append(
                    PlanarFramePose(
                        timestamp_sec=ts,
                        frame_index=frame_idx,
                        corner_pins=poses[-1].corner_pins,
                        homography_3x3=poses[-1].homography_3x3,
                        inlier_ratio=0.0,
                        visible=False,
                    )
                )
                frame_idx += 1
                continue

            src_pts = np.float32([kp0[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
            dst_pts = np.float32([kp1[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)
            H, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 4.0)
            if H is None or mask is None:
                poses.append(
                    PlanarFramePose(
                        timestamp_sec=ts,
                        frame_index=frame_idx,
                        corner_pins=poses[-1].corner_pins,
                        homography_3x3=poses[-1].homography_3x3,
                        inlier_ratio=0.0,
                        visible=False,
                    )
                )
                frame_idx += 1
                continue

            inlier_r = float(mask.ravel().sum()) / float(len(matches))
            warped = cv2.perspectiveTransform(quad_arr, H).reshape(4, 2)
            poses.append(
                PlanarFramePose(
                    timestamp_sec=ts,
                    frame_index=frame_idx,
                    corner_pins=[[round(float(pt[0]), 2), round(float(pt[1]), 2)] for pt in warped],
                    homography_3x3=[[round(float(v), 6) for v in row] for row in H],
                    inlier_ratio=round(inlier_r, 4),
                    visible=inlier_r >= 0.25,
                )
            )
            frame_idx += 1
    finally:
        cap.release()

    mean_inlier = float(np.mean([p.inlier_ratio for p in poses])) if poses else 0.0
    return PlanarTrackResult(
        asset_id=asset_id,
        poses=poses,
        mean_inlier_ratio=round(mean_inlier, 4),
        limitations=[
            "Requires textured planar surfaces; motion blur, specular reflections, or severe >60deg perspective foreshortening degrade RANSAC homography."
        ],
    )


def ok_open(cap: cv2.VideoCapture) -> bool:
    return bool(cap.isOpened())
