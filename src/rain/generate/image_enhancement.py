"""Classical Image Upscaling & Detail Enhancement (Explicitly Non-Neural)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from rain.core.security import assert_not_source_media, validate_local_path
from rain.generate.schemas import EnhancementRequest


def enhance_image_classical(request: EnhancementRequest) -> Path:
    """Apply Lanczos4 upscaling + unsharp masking (labeled classical, not Real-ESRGAN)."""
    in_p = validate_local_path(request.input_path, must_exist=True)
    out_p = validate_local_path(request.output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    assert_not_source_media(out_p, [in_p])

    img = cv2.imread(str(in_p))
    if img is None:
        raise ValueError(f"Unable to read image: {in_p}")
    h, w = img.shape[:2]
    up = cv2.resize(img, (w * request.scale_factor, h * request.scale_factor), interpolation=cv2.INTER_LANCZOS4)
    if request.sharpen_amount > 0:
        blur = cv2.GaussianBlur(up, (5, 5), 0)
        up = np.clip(up.astype(np.float32) * (1.0 + request.sharpen_amount) - blur.astype(np.float32) * request.sharpen_amount, 0, 255).astype(np.uint8)
    cv2.imwrite(str(out_p), up)
    return out_p
