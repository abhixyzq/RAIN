"""Abstract rendering backend interface for FFmpeg and future NLE/3D backends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from pydantic import BaseModel, Field

from rain.timeline.models import Project, Timeline


class UnsupportedRenderOperationError(ValueError):
    """Raised when a timeline contains effects or features not supported by the backend."""


class RenderResult(BaseModel):
    """Verified render output summary."""

    backend: str
    output_path: str
    encoder_used: str
    fallback_used: bool = False
    duration_seconds: float
    render_time_seconds: float
    file_size_bytes: int
    width: int
    height: int
    video_codec: str | None = None
    audio_codec: str | None = None
    warnings: list[str] = Field(default_factory=list)


class RenderBackend(ABC):
    """Abstract interface for RAIN rendering backends (FFmpeg, MLT, Kdenlive, Blender, Resolve)."""

    @property
    @abstractmethod
    def backend_name(self) -> str:
        """Human-readable backend identifier."""

    @abstractmethod
    def validate_for_render(self, timeline: Timeline) -> list[str]:
        """Return validation errors if the timeline cannot be rendered by this backend."""

    @abstractmethod
    def render(self, project: Project, output_path: Path) -> RenderResult:
        """Render the project's active timeline to `output_path`."""
