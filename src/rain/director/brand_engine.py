"""Brand Intelligence & Reference-Based Creative Direction."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

from rain.core.security import atomic_write_text
from rain.vision.schemas import ReferenceStyleReport
from rain.vision.text_analyzer import BrandProfile


class BrandStore:
    """Stores project-scoped or explicitly authorized reusable BrandProfiles (never invents claims)."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def save_brand(self, project_id: str, profile: BrandProfile) -> Path:
        target = (self.root_dir / f"{project_id}.brand.json").resolve()
        return atomic_write_text(target, profile.model_dump_json(indent=2))

    def load_brand(self, project_id: str) -> BrandProfile | None:
        target = (self.root_dir / f"{project_id}.brand.json").resolve()
        if not target.is_file():
            return None
        return BrandProfile.model_validate_json(target.read_text(encoding="utf-8"))


class ReferenceDirectionGuidance(BaseModel):
    """Creative pacing/color guidance derived from ReferenceStyleReport without copying assets."""

    target_avg_shot_seconds: float
    target_cuts_per_minute: float
    pacing_profile: str
    brightness_reference: float
    saturation_reference: float
    notes: list[str] = Field(default_factory=list)


def derive_reference_guidance(ref: ReferenceStyleReport) -> ReferenceDirectionGuidance:
    """Convert measured reference video properties into adaptable editing guidance."""
    return ReferenceDirectionGuidance(
        target_avg_shot_seconds=ref.avg_shot_duration_seconds,
        target_cuts_per_minute=ref.cuts_per_minute,
        pacing_profile=ref.pacing_profile,
        brightness_reference=ref.mean_brightness,
        saturation_reference=ref.mean_saturation,
        notes=[
            f"Inspired by measured reference pacing ({ref.pacing_profile}, {ref.cuts_per_minute} cuts/min).",
            "No copyrighted music, logos, or identifiable assets copied from reference.",
        ],
    )
