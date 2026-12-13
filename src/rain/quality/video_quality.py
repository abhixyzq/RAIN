"""Streaming Video & Frame Quality Analysis + FFmpeg SSIM/PSNR Full-Reference Metrics."""

from __future__ import annotations

import re
from pathlib import Path

import cv2
import numpy as np

from rain.core.security import validate_local_path
from rain.media.ffmpeg import FfmpegRunner
from rain.quality.schemas import QualityDefect, QualityEvidence, QualityMetric, QualityProfile

_SSIM_RE = re.compile(r"All:([0-9.]+)")
_PSNR_RE = re.compile(r"average:([0-9.]+|inf)")


def analyze_video_frames_streaming(
    video_path: Path | str,
    profile: QualityProfile,
    *,
    sample_stride: int = 3,
    max_samples: int = 120,
) -> tuple[list[QualityMetric], list[QualityDefect]]:
    """Stream video frames without loading entire video into RAM, detecting black/frozen/blur/exposure defects."""
    vp = validate_local_path(video_path, must_exist=True)
    cap = cv2.VideoCapture(str(vp))
    if not cap.isOpened():
        return [], [
            QualityDefect(
                category="VIDEO_TECHNICAL",
                severity="CRITICAL",
                summary=f"Unable to open video for frame inspection: {vp}",
                evidence=QualityEvidence(source="MEASURED", asset_or_ref=str(vp)),
            )
        ]

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    prev_gray: np.ndarray | None = None
    black_ts: list[float] = []
    frozen_ts: list[float] = []
    sharpness_vals: list[float] = []
    luma_vals: list[float] = []
    clip_high_ratios: list[float] = []

    idx = 0
    sampled = 0
    try:
        while sampled < max_samples:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % max(1, sample_stride) == 0:
                ts = round(idx / fps, 3)
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                mean_l = float(np.mean(gray))
                luma_vals.append(mean_l)
                if mean_l < 5.0 and float(np.std(gray)) < 2.0:
                    black_ts.append(ts)
                lap = float(cv2.Laplacian(gray, cv2.CV_64F).var())
                sharpness_vals.append(lap)
                clip_high_ratios.append(float(np.mean(gray >= 253)))

                if prev_gray is not None:
                    diff = float(np.mean(np.abs(gray.astype(np.float32) - prev_gray.astype(np.float32))))
                    if diff < 0.08:
                        frozen_ts.append(ts)
                prev_gray = gray
                sampled += 1
            idx += 1
    finally:
        cap.release()

    n = max(1, sampled)
    black_ratio = len(black_ts) / float(n)
    frozen_ratio = len(frozen_ts) / float(max(1, n - 1))
    mean_sharp = float(np.mean(sharpness_vals)) if sharpness_vals else 0.0
    mean_luma = float(np.mean(luma_vals)) if luma_vals else 0.0
    mean_clip = float(np.mean(clip_high_ratios)) if clip_high_ratios else 0.0

    metrics = [
        QualityMetric(name="sampled_frames", value=float(sampled), unit="frames"),
        QualityMetric(name="black_frame_ratio", value=round(black_ratio, 4), passed=black_ratio <= profile.max_black_frame_ratio),
        QualityMetric(name="frozen_frame_ratio", value=round(frozen_ratio, 4), passed=frozen_ratio <= profile.max_frozen_frame_ratio),
        QualityMetric(name="mean_sharpness_laplacian", value=round(mean_sharp, 2), passed=mean_sharp >= profile.min_sharpness_laplacian),
        QualityMetric(name="mean_luma", value=round(mean_luma, 2)),
        QualityMetric(name="highlight_clipping_ratio", value=round(mean_clip, 4), passed=mean_clip <= 0.15),
    ]
    defects: list[QualityDefect] = []
    if black_ratio > profile.max_black_frame_ratio:
        defects.append(
            QualityDefect(
                category="VIDEO_TEMPORAL",
                severity="HIGH",
                summary=f"Unexpected black frames detected ({len(black_ts)}/{sampled} sampled frames).",
                evidence=QualityEvidence(
                    source="MEASURED",
                    asset_or_ref=str(vp),
                    timestamps_sec=black_ts[:10],
                    measured_value=round(black_ratio, 4),
                    expected_value=f"<= {profile.max_black_frame_ratio}",
                ),
            )
        )
    if frozen_ratio > profile.max_frozen_frame_ratio:
        defects.append(
            QualityDefect(
                category="VIDEO_TEMPORAL",
                severity="MEDIUM",
                summary=f"Excessive frozen-frame sequence detected ({len(frozen_ts)}/{max(1, sampled-1)} intervals).",
                evidence=QualityEvidence(
                    source="MEASURED",
                    asset_or_ref=str(vp),
                    timestamps_sec=frozen_ts[:10],
                    measured_value=round(frozen_ratio, 4),
                    expected_value=f"<= {profile.max_frozen_frame_ratio}",
                ),
            )
        )
    if mean_clip > 0.15:
        defects.append(
            QualityDefect(
                category="COLOR",
                severity="MEDIUM",
                summary=f"Highlight clipping detected ({mean_clip:.1%} pixels >= 253).",
                evidence=QualityEvidence(source="MEASURED", asset_or_ref=str(vp), measured_value=round(mean_clip, 4), expected_value="<= 0.15"),
            )
        )
    return metrics, defects


def compute_full_reference_ssim_psnr(
    distorted_video: Path | str,
    reference_video: Path | str,
    *,
    runner: FfmpegRunner | None = None,
) -> dict[str, float | None]:
    """Compute FFmpeg SSIM and PSNR between two aligned videos of identical resolution."""
    dv = validate_local_path(distorted_video, must_exist=True)
    rv = validate_local_path(reference_video, must_exist=True)
    r = runner or FfmpegRunner()
    res = r.run_ffmpeg(
        ["-i", str(dv), "-i", str(rv), "-lavfi", "[0:v][1:v]ssim;[0:v][1:v]psnr", "-f", "null", "-"],
        timeout=60.0,
    )
    m_s = _SSIM_RE.search(res.stderr)
    m_p = _PSNR_RE.search(res.stderr)
    ssim_val = float(m_s.group(1)) if m_s else None
    psnr_val = None
    if m_p:
        psnr_val = 100.0 if m_p.group(1) == "inf" else float(m_p.group(1))
    return {"ssim": ssim_val, "psnr": psnr_val}
