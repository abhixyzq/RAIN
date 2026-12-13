"""Generated Asset Integrity & Quality Validator."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from rain.core.security import validate_local_path
from rain.generate.schemas import AssetQualityReport
from rain.media.scanner import inspect_media_file


def validate_generated_image(image_path: Path | str) -> AssetQualityReport:
    p = validate_local_path(image_path, must_exist=True)
    img = cv2.imread(str(p))
    if img is None:
        return AssetQualityReport(valid=False, issues=["Unable to decode generated image."])
    h, w = img.shape[:2]
    std = float(np.std(img))
    mean_l = float(np.mean(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)))
    is_blank = std < 1.0
    issues = ["Image appears blank/uniform."] if is_blank else []
    return AssetQualityReport(
        valid=not is_blank,
        width=w,
        height=h,
        is_blank=is_blank,
        mean_luma=round(mean_l, 2),
        issues=issues,
    )


def validate_generated_video(video_path: Path | str) -> AssetQualityReport:
    p = validate_local_path(video_path, must_exist=True)
    info = inspect_media_file(p)
    if info.status != "valid":
        return AssetQualityReport(valid=False, issues=[info.error or "Invalid video file."])
    cap = cv2.VideoCapture(str(p))
    ok, frame = cap.read()
    cap.release()
    mean_l = float(np.mean(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))) if ok and frame is not None else 0.0
    return AssetQualityReport(
        valid=ok,
        width=info.width,
        height=info.height,
        duration_seconds=info.duration_seconds,
        is_blank=not ok,
        mean_luma=round(mean_l, 2),
        issues=[] if ok else ["Failed to decode first frame."],
    )
