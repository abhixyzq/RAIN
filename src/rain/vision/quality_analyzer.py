"""Deterministic OpenCV visual quality analysis with explainable metric contributions."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from pydantic import BaseModel, Field

from rain.vision.schemas import AnalysisProvenance, VisualQualityReport


class QualityPriorities(BaseModel):
    """User-configurable weights for explainable technical quality scoring."""

    sharpness_weight: float = Field(default=0.35, ge=0.0, le=1.0)
    exposure_weight: float = Field(default=0.30, ge=0.0, le=1.0)
    contrast_weight: float = Field(default=0.20, ge=0.0, le=1.0)
    stability_weight: float = Field(default=0.15, ge=0.0, le=1.0)


def analyze_frame_quality(
    frame_path: Path | str,
    *,
    asset_id: str,
    timestamp_seconds: float | None = None,
    shake_indicator: float = 0.0,
    frozen_frame_detected: bool = False,
    priorities: QualityPriorities | None = None,
) -> VisualQualityReport:
    """Measure deterministic technical quality metrics on a single image frame."""
    img = cv2.imread(str(frame_path))
    if img is None:
        raise ValueError(f"Could not read frame image: '{frame_path}'")

    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    sharpness_score = round(min(1.0, lap_var / 300.0), 4)

    brightness_mean = round(float(gray.mean()), 2)
    contrast_std = round(float(gray.std()), 2)
    saturation_mean = round(float(hsv[:, :, 1].mean()), 2)

    total_px = float(gray.size)
    under_ratio = round(float(np.sum(gray < 20)) / total_px, 4)
    over_ratio = round(float(np.sum(gray > 240)) / total_px, 4)
    clipping_ratio = round(min(1.0, under_ratio + over_ratio), 4)

    # Exposure score peaks near mid-luminance and penalizes severe clipping
    lum_norm = 1.0 - min(1.0, abs(brightness_mean - 127.5) / 127.5)
    exposure_score = round(max(0.0, (0.6 * lum_norm) + (0.4 * (1.0 - clipping_ratio))), 4)

    # High-frequency noise estimate using Gaussian residual
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    noise_est = round(float(np.std(gray.astype(np.float32) - blurred.astype(np.float32))), 3)

    black_detected = bool(brightness_mean < 8.0 and contrast_std < 5.0)
    contrast_score = round(min(1.0, contrast_std / 64.0), 4)
    stability_score = round(max(0.0, 1.0 - min(1.0, shake_indicator / 10.0)), 4)

    p = priorities or QualityPriorities()
    w_sum = max(1e-6, p.sharpness_weight + p.exposure_weight + p.contrast_weight + p.stability_weight)
    contrib = {
        "sharpness": round((p.sharpness_weight / w_sum) * sharpness_score, 4),
        "exposure": round((p.exposure_weight / w_sum) * exposure_score, 4),
        "contrast": round((p.contrast_weight / w_sum) * contrast_score, 4),
        "stability": round((p.stability_weight / w_sum) * stability_score, 4),
    }
    overall = round(min(1.0, sum(contrib.values())), 4)

    return VisualQualityReport(
        asset_id=asset_id,
        timestamp_seconds=timestamp_seconds,
        blur_laplacian_var=round(lap_var, 2),
        sharpness_score=sharpness_score,
        brightness_mean=brightness_mean,
        contrast_std=contrast_std,
        saturation_mean=saturation_mean,
        exposure_score=exposure_score,
        underexposed_ratio=under_ratio,
        overexposed_ratio=over_ratio,
        clipping_ratio=clipping_ratio,
        noise_estimate=noise_est,
        black_frame_detected=black_detected,
        frozen_frame_detected=frozen_frame_detected,
        shake_indicator=round(shake_indicator, 3),
        width=w,
        height=h,
        overall_technical_score=overall,
        metric_contributions=contrib,
        provenance=AnalysisProvenance(
            method="deterministic_cv",
            model_id="opencv_quality_v1",
            is_measured=True,
            confidence=1.0,
            uncertainty_notes="Technical signal metrics only; artistic darkness/bokeh is not penalized as error.",
        ),
    )
