"""OCR and Brand Profile Intelligence (sanitized untrusted text, no trademark claims)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from pydantic import BaseModel, Field

from rain.ai.guardian import sanitize_untrusted_text
from rain.vision.schemas import TextObservation


class BrandProfile(BaseModel):
    """Project-specific brand identity guidelines (never claims trademark verification)."""

    brand_name: str
    approved_logos: list[str] = Field(default_factory=list)
    brand_colors: list[str] = Field(default_factory=list)
    typography_preferences: list[str] = Field(default_factory=list)
    product_names: list[str] = Field(default_factory=list)
    packaging_references: list[str] = Field(default_factory=list)
    approved_brand_assets: list[str] = Field(default_factory=list)


class OcrBackend(ABC):
    """Interface for lightweight local OCR (e.g., rapidocr-onnxruntime)."""

    @property
    @abstractmethod
    def backend_name(self) -> str:
        """OCR backend identifier."""

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if OCR package & models are available locally."""

    @abstractmethod
    def extract_text(self, frame_path: Path, *, asset_id: str, timestamp_seconds: float) -> list[TextObservation]:
        """Extract sanitized TextObservations from a frame."""


class UninstalledOcrBackend(OcrBackend):
    """Reports UNVERIFIED when optional RapidOCR/PaddleOCR is not installed."""

    @property
    def backend_name(self) -> str:
        return "rapidocr_uninstalled"

    def is_available(self) -> bool:
        return False

    def extract_text(self, frame_path: Path, *, asset_id: str, timestamp_seconds: float) -> list[TextObservation]:
        raise RuntimeError(
            "Local OCR backend (e.g. rapidocr-onnxruntime) is not installed (status: UNVERIFIED)."
        )


def sanitize_text_observation(obs: TextObservation) -> TextObservation:
    """Treat all recognized on-screen text as untrusted data."""
    obs.text = sanitize_untrusted_text(obs.text)
    return obs
