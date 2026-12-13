"""Reference & Product Consistency Engine (Color/Histogram Comparison + Real-Product Preservation)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from rain.core.security import validate_local_path
from rain.generate.schemas import ConsistencyProfile


def check_reference_consistency(
    reference_path: Path | str,
    target_path: Path | str,
    *,
    reference_asset_id: str,
    min_similarity: float = 0.35,
) -> ConsistencyProfile:
    """Compare HSV color distribution and luminance between reference and target frame/image."""
    rp = validate_local_path(reference_path, must_exist=True)
    tp = validate_local_path(target_path, must_exist=True)
    ref_img = cv2.imread(str(rp))
    tgt_img = cv2.imread(str(tp))
    if ref_img is None or tgt_img is None:
        raise ValueError("Unable to decode reference or target image.")

    h1 = cv2.calcHist([cv2.cvtColor(ref_img, cv2.COLOR_BGR2HSV)], [0, 1], None, [16, 16], [0, 180, 0, 256])
    h2 = cv2.calcHist([cv2.cvtColor(tgt_img, cv2.COLOR_BGR2HSV)], [0, 1], None, [16, 16], [0, 180, 0, 256])
    cv2.normalize(h1, h1)
    cv2.normalize(h2, h2)
    sim = max(0.0, min(1.0, float(cv2.compareHist(h1, h2, cv2.HISTCMP_CORREL))))

    l1 = float(np.mean(cv2.cvtColor(ref_img, cv2.COLOR_BGR2GRAY)))
    l2 = float(np.mean(cv2.cvtColor(tgt_img, cv2.COLOR_BGR2GRAY)))
    delta = abs(l1 - l2)
    passed = sim >= min_similarity
    notes = [
        "Commercial product policy: prefer compositing the authentic product over a generated background rather than regenerating product packaging."
    ]
    return ConsistencyProfile(
        reference_asset_id=reference_asset_id,
        target_path=str(tp),
        histogram_similarity=round(sim, 4),
        mean_luma_delta=round(delta, 2),
        passed=passed,
        notes=notes,
    )
