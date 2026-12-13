"""Extensible Object & Product Detection Engine (honest capability status reporting)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from rain.vision.schemas import ObjectObservation


class ObjectDetectionBackend(ABC):
    """Interface for local ONNX/OpenVINO/YOLO or future SAM-2 object detection."""

    @property
    @abstractmethod
    def backend_name(self) -> str:
        """Identifier of the detection backend."""

    @abstractmethod
    def is_available(self) -> bool:
        """Return True only when runtime and verified local weights are installed."""

    @abstractmethod
    def detect(self, frame_path: Path, *, asset_id: str, timestamp_seconds: float) -> list[ObjectObservation]:
        """Run object detection on a single frame."""


class UninstalledObjectBackend(ObjectDetectionBackend):
    """Honest placeholder reporting UNVERIFIED when no local object model weights are installed."""

    @property
    def backend_name(self) -> str:
        return "local_onnx_detector_uninstalled"

    def is_available(self) -> bool:
        return False

    def detect(self, frame_path: Path, *, asset_id: str, timestamp_seconds: float) -> list[ObjectObservation]:
        raise RuntimeError(
            "Local object detection model is not installed (status: UNVERIFIED). "
            "Approve and install an ONNX/OpenVINO detector in models/ to enable local bounding-box detection."
        )
