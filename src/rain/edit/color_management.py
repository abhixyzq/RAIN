"""Color Management & OpenColorIO Interface (honest capability reporting)."""

from __future__ import annotations

import importlib.util
from typing import Literal

from pydantic import BaseModel


class ColorSpaceSpec(BaseModel):
    """Explicit color pipeline metadata."""

    input_color_space: Literal["Rec.709", "sRGB", "Rec.2020", "Log", "unknown"] = "Rec.709"
    working_color_space: Literal["Rec.709", "Linear_sRGB"] = "Rec.709"
    output_color_space: Literal["Rec.709", "sRGB"] = "Rec.709"
    hdr_mastering_supported: bool = False


def is_opencolorio_available() -> bool:
    return importlib.util.find_spec("PyOpenColorIO") is not None


def get_color_management_status() -> dict[str, object]:
    ocio = is_opencolorio_available()
    return {
        "working_space": "Rec.709 (FFmpeg 8-bit/10-bit pipeline)",
        "opencolorio_installed": ocio,
        "hdr_mastering_status": "UNVERIFIED (Rec.709 SDR verified; full HDR mastering requires OCIO + 10-bit verification)",
    }
