"""Multi-Object Tracking Engine (IoU + Centroid + HSV Histogram with Occlusion Tracking)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from rain.core.security import validate_local_path
from rain.visual.detector import detect_objects_in_frame
from rain.visual.schemas import (
    BoundingBox,
    ObjectDetection,
    ObjectTrack,
    OcclusionEvent,
    TrackedFrameBox,
    TrackingConfidence,
)


def _hsv_hist(frame: np.ndarray, box: BoundingBox) -> np.ndarray:
    x1 = max(0, int(box.x))
    y1 = max(0, int(box.y))
    x2 = min(frame.shape[1], int(box.x2))
    y2 = min(frame.shape[0], int(box.y2))
    if x2 <= x1 or y2 <= y1:
        return np.zeros((16,), dtype=np.float32)
    roi = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([roi], [0], None, [16], [0, 180]).flatten()
    norm = float(hist.sum())
    return (hist / norm).astype(np.float32) if norm > 0 else hist.astype(np.float32)


@dataclass
class _ActiveTrack:
    track_id: str
    label: str
    frames: list[TrackedFrameBox] = field(default_factory=list)
    hist: np.ndarray = field(default_factory=lambda: np.zeros((16,), dtype=np.float32))
    lost_count: int = 0
    lost_start_sec: float | None = None
    occlusions: list[OcclusionEvent] = field(default_factory=list)


def track_objects_in_video(
    video_path: Path | str,
    *,
    asset_id: str,
    query: str | None = None,
    max_lost_frames: int = 12,
    sample_stride: int = 1,
    max_frames: int = 450,
) -> list[ObjectTrack]:
    """Track multiple objects across video frames with persistent IDs and occlusion intervals."""
    vpath = validate_local_path(video_path, must_exist=True)
    cap = cv2.VideoCapture(str(vpath))
    if not cap.isOpened():
        raise ValueError(f"Unable to open video for tracking: {vpath}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    active: list[_ActiveTrack] = []
    finished: list[_ActiveTrack] = []
    next_id = 1
    prev_frame: np.ndarray | None = None
    frame_idx = 0
    processed = 0

    try:
        while processed < max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            if frame_idx % max(1, sample_stride) != 0:
                frame_idx += 1
                continue

            ts = frame_idx / fps
            dets = detect_objects_in_frame(
                frame,
                asset_id=asset_id,
                timestamp_sec=ts,
                query=query,
                prev_frame_bgr=prev_frame,
            )
            prev_frame = frame.copy()

            unmatched_dets = list(range(len(dets)))
            diag = float(np.hypot(frame.shape[1], frame.shape[0]))

            # Greedy score matching (IoU + normalized center proximity + histogram cosine)
            pairs: list[tuple[float, int, int]] = []
            for ti, tr in enumerate(active):
                last_box = tr.frames[-1].bbox
                lx, ly = last_box.center
                for di in unmatched_dets:
                    dbox = dets[di].bbox
                    iou = last_box.iou(dbox)
                    dx, dy = dbox.center
                    dist_norm = float(np.hypot(dx - lx, dy - ly)) / max(1.0, diag)
                    if iou < 0.05 and dist_norm > 0.22:
                        continue
                    dhist = _hsv_hist(frame, dbox)
                    hsim = float(np.dot(tr.hist, dhist)) / max(1e-6, float(np.linalg.norm(tr.hist) * np.linalg.norm(dhist)))
                    score = 0.45 * iou + 0.35 * (1.0 - min(1.0, dist_norm * 4.0)) + 0.20 * hsim
                    pairs.append((score, ti, di))

            pairs.sort(key=lambda x: x[0], reverse=True)
            matched_t: set[int] = set()
            matched_d: set[int] = set()
            for score, ti, di in pairs:
                if ti in matched_t or di in matched_d or score < 0.25:
                    continue
                matched_t.add(ti)
                matched_d.add(di)
                tr = active[ti]
                det = dets[di]
                if tr.lost_start_sec is not None:
                    tr.occlusions.append(
                        OcclusionEvent(track_id=tr.track_id, start_sec=round(tr.lost_start_sec, 4), end_sec=round(ts, 4))
                    )
                    tr.lost_start_sec = None
                tr.lost_count = 0
                tr.frames.append(
                    TrackedFrameBox(timestamp_sec=round(ts, 4), frame_index=frame_idx, bbox=det.bbox, confidence=det.confidence)
                )
                tr.hist = 0.7 * tr.hist + 0.3 * _hsv_hist(frame, det.bbox)

            # Update unmatched tracks
            still_active: list[_ActiveTrack] = []
            for ti, tr in enumerate(active):
                if ti not in matched_t:
                    tr.lost_count += 1
                    if tr.lost_start_sec is None:
                        tr.lost_start_sec = ts
                    if tr.lost_count <= max_lost_frames:
                        still_active.append(tr)
                    else:
                        tr.occlusions.append(
                            OcclusionEvent(track_id=tr.track_id, start_sec=round(tr.lost_start_sec, 4), end_sec=round(ts, 4), reason="track_terminated")
                        )
                        finished.append(tr)
                else:
                    still_active.append(tr)

            # Spawn new tracks for unmatched detections
            for di, det in enumerate(dets):
                if di in matched_d:
                    continue
                tid = f"trk_{next_id:03d}"
                next_id += 1
                still_active.append(
                    _ActiveTrack(
                        track_id=tid,
                        label=det.label,
                        frames=[TrackedFrameBox(timestamp_sec=round(ts, 4), frame_index=frame_idx, bbox=det.bbox, confidence=det.confidence)],
                        hist=_hsv_hist(frame, det.bbox),
                    )
                )

            active = still_active
            processed += 1
            frame_idx += 1
    finally:
        cap.release()

    all_tracks = finished + active
    output: list[ObjectTrack] = []
    total_obs = max(1, processed)
    for tr in all_tracks:
        if not tr.frames:
            continue
        confs = [f.confidence for f in tr.frames]
        centers = [f.bbox.center for f in tr.frames]
        jitter = 0.0
        if len(centers) >= 2:
            steps = [float(np.hypot(centers[i][0] - centers[i - 1][0], centers[i][1] - centers[i - 1][1])) for i in range(1, len(centers))]
            jitter = float(np.std(steps))
        output.append(
            ObjectTrack(
                track_id=tr.track_id,
                asset_id=asset_id,
                label=tr.label,
                frames=tr.frames,
                occlusions=tr.occlusions,
                tracking_confidence=TrackingConfidence(
                    mean_confidence=round(float(np.mean(confs)), 4),
                    min_confidence=round(float(np.min(confs)), 4),
                    continuity_ratio=round(min(1.0, len(tr.frames) / float(total_obs)), 4),
                    jitter_px=round(jitter, 3),
                ),
            )
        )
    output.sort(key=lambda t: len(t.frames), reverse=True)
    return output
