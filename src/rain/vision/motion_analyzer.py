"""Deterministic OpenCV optical-flow camera and scene motion analysis."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from rain.core.security import validate_local_path
from rain.vision.schemas import AnalysisProvenance, MotionAnalysis


def analyze_video_motion(
    source_path: Path | str,
    *,
    asset_id: str,
    start_seconds: float = 0.0,
    end_seconds: float | None = None,
    sample_count: int = 8,
) -> MotionAnalysis:
    """Measure motion magnitude, pan/tilt vectors, zoom indicator, and shake via Farneback optical flow."""
    resolved = validate_local_path(source_path, must_exist=True)
    cap = cv2.VideoCapture(str(resolved))
    if not cap.isOpened():
        raise ValueError(f"Could not open video for motion analysis: '{resolved}'")

    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        dur = total_frames / fps if fps > 0 and total_frames > 0 else 1.0
        actual_end = min(dur, end_seconds) if end_seconds is not None else dur
        if actual_end <= start_seconds:
            actual_end = min(dur, start_seconds + 0.5)

        times = np.linspace(start_seconds, max(start_seconds + 0.05, actual_end - 0.05), num=max(2, sample_count))
        prev_gray = None
        mags: list[float] = []
        pans: list[float] = []
        tilts: list[float] = []
        zooms: list[float] = []

        for t in times:
            cap.set(cv2.CAP_PROP_POS_MSEC, float(t) * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            small = cv2.resize(frame, (240, 135), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            if prev_gray is not None:
                flow = cv2.calcOpticalFlowFarneback(prev_gray, gray, None, 0.5, 2, 11, 2, 5, 1.1, 0)
                fx, fy = flow[..., 0], flow[..., 1]
                mag = np.sqrt(fx * fx + fy * fy)
                mags.append(float(mag.mean()))
                pans.append(float(np.median(fx)))
                tilts.append(float(np.median(fy)))

                # Simple radial divergence for zoom indicator
                h, w = fx.shape
                cy, cx = h / 2.0, w / 2.0
                y_grid, x_grid = np.mgrid[0:h, 0:w]
                rx = x_grid - cx
                ry = y_grid - cy
                norm = np.sqrt(rx * rx + ry * ry) + 1e-5
                radial = (fx * rx + fy * ry) / norm
                zooms.append(float(radial.mean()))
            prev_gray = gray

        mean_mag = round(float(np.mean(mags)), 3) if mags else 0.0
        peak_mag = round(float(np.max(mags)), 3) if mags else 0.0
        dom_pan = round(float(np.mean(pans)), 3) if pans else 0.0
        dom_tilt = round(float(np.mean(tilts)), 3) if tilts else 0.0
        zoom_ind = round(float(np.mean(zooms)), 3) if zooms else 0.0

        # Shake indicator: variance of pan/tilt reversals
        shake = round(float(np.std(pans) + np.std(tilts)), 3) if len(pans) > 1 else 0.0

        if mean_mag < 0.35:
            intensity = "static"
        elif mean_mag < 1.5:
            intensity = "low"
        elif mean_mag < 4.0:
            intensity = "moderate"
        else:
            intensity = "high"

        return MotionAnalysis(
            asset_id=asset_id,
            start_seconds=round(start_seconds, 3),
            end_seconds=round(actual_end, 3),
            mean_motion_magnitude=mean_mag,
            peak_motion_magnitude=peak_mag,
            motion_intensity=intensity,
            dominant_pan_x=dom_pan,
            dominant_tilt_y=dom_tilt,
            zoom_indicator=zoom_ind,
            is_static_camera=(mean_mag < 0.4),
            shake_score=shake,
            provenance=AnalysisProvenance(
                method="deterministic_cv",
                model_id="opencv_farneback_flow",
                is_measured=True,
                confidence=1.0,
            ),
        )
    finally:
        cap.release()
