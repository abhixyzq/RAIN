"""Executable Object Detection Engine (Classical Salience/Color/Motion + Registry Gate)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import cv2
import numpy as np

from rain.core.security import validate_local_path
from rain.visual.schemas import BoundingBox, ObjectDetection, VisualAnalysisProvenance

_COLOR_HSV_RANGES: dict[str, tuple[tuple[int, int, int], tuple[int, int, int]]] = {
    "red": ((0, 90, 70), (10, 255, 255)),
    "red_hi": ((170, 90, 70), (180, 255, 255)),
    "blue": ((95, 80, 60), (135, 255, 255)),
    "green": ((38, 70, 60), (85, 255, 255)),
    "gold": ((18, 90, 90), (35, 255, 255)),
    "yellow": ((18, 90, 90), (35, 255, 255)),
}


def _nms_boxes(detections: list[ObjectDetection], iou_threshold: float = 0.45) -> list[ObjectDetection]:
    ordered = sorted(detections, key=lambda d: d.confidence, reverse=True)
    kept: list[ObjectDetection] = []
    for det in ordered:
        if all(det.bbox.iou(k.bbox) < iou_threshold for k in kept):
            kept.append(det)
    return kept


def detect_objects_in_frame(
    frame_bgr: np.ndarray,
    *,
    asset_id: str,
    timestamp_sec: float = 0.0,
    query: str | None = None,
    min_area_ratio: float = 0.005,
    max_area_ratio: float = 0.75,
    confidence_threshold: float = 0.35,
    prev_frame_bgr: np.ndarray | None = None,
) -> list[ObjectDetection]:
    """Detect foreground/salient objects in a BGR frame using deterministic OpenCV CV."""
    h, w = frame_bgr.shape[:2]
    frame_area = float(h * w)
    if frame_area <= 0:
        return []

    hsv = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2HSV)
    q_lower = (query or "").lower()

    # 1. Optional color-hint mask if query mentions a supported color
    matched_color = None
    for cname in ("red", "blue", "green", "gold", "yellow"):
        if cname in q_lower:
            matched_color = cname
            break

    if matched_color is not None:
        lo, hi = _COLOR_HSV_RANGES[matched_color]
        mask = cv2.inRange(hsv, np.array(lo, dtype=np.uint8), np.array(hi, dtype=np.uint8))
        if matched_color == "red":
            lo2, hi2 = _COLOR_HSV_RANGES["red_hi"]
            mask = cv2.bitwise_or(mask, cv2.inRange(hsv, np.array(lo2, dtype=np.uint8), np.array(hi2, dtype=np.uint8)))
        label_base = f"{matched_color}_object"
        method_name = "opencv_hsv_color_salience"
    else:
        # 2. General salience: combine border-background color delta + optional frame-diff motion
        border = np.concatenate([frame_bgr[0, :], frame_bgr[-1, :], frame_bgr[:, 0], frame_bgr[:, -1]], axis=0)
        bg_med = np.median(border, axis=0).astype(np.float32)
        diff_bg = np.linalg.norm(frame_bgr.astype(np.float32) - bg_med, axis=2)
        fg_mask = (diff_bg > 28.0).astype(np.uint8) * 255
        if prev_frame_bgr is not None and prev_frame_bgr.shape == frame_bgr.shape:
            mot = cv2.absdiff(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY), cv2.cvtColor(prev_frame_bgr, cv2.COLOR_BGR2GRAY))
            _, mot_mask = cv2.threshold(mot, 18, 255, cv2.THRESH_BINARY)
            fg_mask = cv2.bitwise_or(fg_mask, mot_mask)
        mask = fg_mask
        label_base = "salient_object"
        method_name = "opencv_salience_motion_detector"

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    raw: list[ObjectDetection] = []
    for cnt in contours:
        x, y, bw, bh = cv2.boundingRect(cnt)
        area_r = (bw * bh) / frame_area
        if area_r < min_area_ratio or area_r > max_area_ratio:
            continue
        roi_mask = mask[y : y + bh, x : x + bw]
        fill_density = float(np.count_nonzero(roi_mask)) / float(max(1, bw * bh))
        conf = min(0.99, max(0.3, 0.45 + 0.5 * fill_density))
        if conf < confidence_threshold:
            continue
        raw.append(
            ObjectDetection(
                label=label_base,
                confidence=round(conf, 4),
                bbox=BoundingBox(x=float(x), y=float(y), width=float(bw), height=float(bh), frame_width=w, frame_height=h),
                provenance=VisualAnalysisProvenance(
                    asset_id=asset_id,
                    timestamp_sec=round(timestamp_sec, 4),
                    method=method_name,
                    model_id="opencv_salience_motion_detector",
                    backend="opencv_classical",
                    is_ai_model=False,
                    confidence=round(conf, 4),
                ),
                attributes={"area_ratio": round(area_r, 4), "query": query or ""},
            )
        )

    return _nms_boxes(raw, iou_threshold=0.45)


def detect_objects_in_video(
    video_path: Path | str,
    *,
    asset_id: str,
    query: str | None = None,
    sample_stride: int = 1,
    max_frames: int = 300,
    confidence_threshold: float = 0.35,
) -> list[ObjectDetection]:
    """Run frame-level object detection across a local video without modifying source."""
    vpath = validate_local_path(video_path, must_exist=True)
    cap = cv2.VideoCapture(str(vpath))
    if not cap.isOpened():
        raise ValueError(f"Unable to open video for object detection: {vpath}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    results: list[ObjectDetection] = []
    prev: np.ndarray | None = None
    idx = 0
    processed = 0
    try:
        while processed < max_frames:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % max(1, sample_stride) == 0:
                ts = idx / fps
                results.extend(
                    detect_objects_in_frame(
                        frame,
                        asset_id=asset_id,
                        timestamp_sec=ts,
                        query=query,
                        confidence_threshold=confidence_threshold,
                        prev_frame_bgr=prev,
                    )
                )
                prev = frame.copy()
                processed += 1
            idx += 1
    finally:
        cap.release()
    return results
