"""Classical Static/Frame Object Removal via OpenCV Inpainting (Not temporal AI video inpainting)."""

from __future__ import annotations

import cv2
import numpy as np


def inpaint_frame_telea(
    frame_bgr: np.ndarray,
    mask_u8: np.ndarray,
    *,
    radius: float = 4.0,
) -> np.ndarray:
    """Remove masked region on a single frame via OpenCV Telea inpainting."""
    _, bin_m = cv2.threshold(mask_u8, 127, 255, cv2.THRESH_BINARY)
    return cv2.inpaint(frame_bgr, bin_m, inpaintRadius=radius, flags=cv2.INPAINT_TELEA)
