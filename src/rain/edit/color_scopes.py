"""Machine-readable Color Scopes (Histograms, RGB Parade, Waveform, Vectorscope) via OpenCV."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from pydantic import BaseModel, Field


class ColorScopesReport(BaseModel):
    """Machine-readable scope data for UI rendering and AI-assisted correction."""

    width: int
    height: int
    luma_mean: float
    luma_std: float
    clipping_low_ratio: float
    clipping_high_ratio: float
    saturation_mean: float
    r_mean: float
    g_mean: float
    b_mean: float
    luma_histogram_32: list[int] = Field(default_factory=list)
    r_histogram_32: list[int] = Field(default_factory=list)
    g_histogram_32: list[int] = Field(default_factory=list)
    b_histogram_32: list[int] = Field(default_factory=list)
    waveform_columns_32: list[float] = Field(default_factory=list)


def compute_color_scopes(image_path: Path | str) -> ColorScopesReport:
    """Compute RGB histograms, parade/channel means, clipping, and waveform columns."""
    img = cv2.imread(str(image_path))
    if img is None:
        raise ValueError(f"Could not read image for color scopes: '{image_path}'")

    h, w = img.shape[:2]
    b_ch, g_ch, r_ch = cv2.split(img)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)

    def _hist32(ch: np.ndarray) -> list[int]:
        hist = cv2.calcHist([ch], [0], None, [32], [0, 256]).flatten()
        return [int(x) for x in hist]

    # 32-column luma waveform summary (mean luma per horizontal slice)
    small_gray = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA)
    waveform_cols = [round(float(small_gray[:, col].mean()), 2) for col in range(32)]

    total = float(gray.size)
    return ColorScopesReport(
        width=w,
        height=h,
        luma_mean=round(float(gray.mean()), 2),
        luma_std=round(float(gray.std()), 2),
        clipping_low_ratio=round(float(np.sum(gray < 10)) / total, 4),
        clipping_high_ratio=round(float(np.sum(gray > 245)) / total, 4),
        saturation_mean=round(float(hsv[:, :, 1].mean()), 2),
        r_mean=round(float(r_ch.mean()), 2),
        g_mean=round(float(g_ch.mean()), 2),
        b_mean=round(float(b_ch.mean()), 2),
        luma_histogram_32=_hist32(gray),
        r_histogram_32=_hist32(r_ch),
        g_histogram_32=_hist32(g_ch),
        b_histogram_32=_hist32(b_ch),
        waveform_columns_32=waveform_cols,
    )
