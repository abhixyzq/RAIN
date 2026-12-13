"""Optional Blender 3D Backend & Secure 3D Scene Spec (Never fabricates Blender renders)."""

from __future__ import annotations

import shutil
from typing import Literal

from pydantic import BaseModel, Field


class Scene3DObject(BaseModel):
    """Typed 3D primitive or validated local model reference."""

    name: str
    kind: Literal["cube", "sphere", "cylinder", "plane", "gltf_asset"]
    asset_path: str | None = None
    location: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    scale: tuple[float, float, float] = (1.0, 1.0, 1.0)
    color_rgb: tuple[float, float, float] = (0.9, 0.7, 0.2)


class Scene3DSpec(BaseModel):
    """Typed 3D scene specification (no arbitrary Python scripts)."""

    scene_name: str
    objects: list[Scene3DObject] = Field(default_factory=list)
    camera_orbit_deg: float = 45.0
    duration_seconds: float = 4.0
    engine: Literal["BLENDER_EEVEE_NEXT", "CYCLES"] = "BLENDER_EEVEE_NEXT"


def get_blender_status() -> dict[str, object]:
    """Dynamically probe for Blender installation without claiming unverified 3D support."""
    bpath = shutil.which("blender")
    return {
        "installed": bpath is not None,
        "executable": bpath,
        "status": "VERIFIED" if bpath else "BLOCKED",
        "reason": "Blender binary available." if bpath else "Blender is not installed on host (requires user approval to install).",
    }
