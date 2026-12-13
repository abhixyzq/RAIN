"""Cinematography intelligence: composition, camera motion, and uncertainty-aware shot classification."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from rain.vision.schemas import AnalysisProvenance, MotionAnalysis, ShotAnalysis, VisualQualityReport


def analyze_shot_cinematography(
    frame_path: Path | str,
    *,
    asset_id: str,
    start_seconds: float,
    end_seconds: float,
    quality: VisualQualityReport | None = None,
    motion: MotionAnalysis | None = None,
) -> ShotAnalysis:
    """Compute deterministic composition metrics and heuristic shot classification with uncertainty."""
    img = cv2.imread(str(frame_path))
    if img is None:
        raise ValueError(f"Could not read frame for shot analysis: '{frame_path}'")

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 60, 160)
    h, w = edges.shape

    edge_points = np.argwhere(edges > 0)
    if len(edge_points) > 10:
        cy = float(edge_points[:, 0].mean() / h)
        cx = float(edge_points[:, 1].mean() / w)
        edge_density = float(len(edge_points) / edges.size)
        neg_space = round(max(0.0, min(1.0, 1.0 - (edge_density * 4.5))), 3)
    else:
        cx, cy = 0.5, 0.5
        edge_density = 0.0
        neg_space = 1.0

    # Rule-of-thirds / center balance score
    thirds_dist = min(abs(cx - 0.333), abs(cx - 0.667), abs(cx - 0.5))
    balance = round(max(0.0, 1.0 - thirds_dist * 2.5), 3)

    # Heuristic shot scale from edge spread (explicitly marked is_measured=False!)
    if edge_density > 0.14:
        shot_scale = "wide"
        conf = 0.45
    elif edge_density > 0.06:
        shot_scale = "medium"
        conf = 0.45
    elif edge_density > 0.015:
        shot_scale = "close_up"
        conf = 0.4
    else:
        shot_scale = "unknown"
        conf = 0.2

    cam_move = "static"
    if motion is not None and not motion.is_static_camera:
        if abs(motion.zoom_indicator) > 0.6:
            cam_move = "zoom"
        elif abs(motion.dominant_pan_x) > abs(motion.dominant_tilt_y) * 1.4 and abs(motion.dominant_pan_x) > 0.5:
            cam_move = "pan"
        elif abs(motion.dominant_tilt_y) > abs(motion.dominant_pan_x) * 1.4 and abs(motion.dominant_tilt_y) > 0.5:
            cam_move = "tilt"
        else:
            cam_move = "handheld_or_complex"

    q_score = quality.overall_technical_score if quality else 0.6
    stab_penalty = min(0.3, (motion.shake_score * 0.05) if motion else 0.0)
    b_roll = round(max(0.0, min(1.0, (0.65 * q_score) + (0.35 * balance) - stab_penalty)), 3)

    return ShotAnalysis(
        asset_id=asset_id,
        start_seconds=round(start_seconds, 3),
        end_seconds=round(end_seconds, 3),
        shot_scale=shot_scale,
        composition_balance=balance,
        negative_space_ratio=neg_space,
        subject_center_x=round(cx, 3),
        subject_center_y=round(cy, 3),
        camera_movement=cam_move,
        b_roll_suitability_score=b_roll,
        provenance=AnalysisProvenance(
            method="deterministic_cv",
            model_id="opencv_composition_heuristic",
            is_measured=False,
            confidence=conf,
            uncertainty_notes=(
                "Composition balance & negative space are measured; shot_scale is a low-confidence "
                "edge-density heuristic unless refined by authorized multimodal inference."
            ),
        ),
    )
