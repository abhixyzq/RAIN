"""Canonical editor-independent timeline and project data models with rational time."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from fractions import Fraction
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

TIMELINE_SCHEMA_VERSION = "1.0.0"

FPS_PRESETS: dict[str, tuple[int, int]] = {
    "23.976": (24000, 1001),
    "24": (24, 1),
    "25": (25, 1),
    "29.97": (30000, 1001),
    "30": (30, 1),
    "50": (50, 1),
    "59.94": (60000, 1001),
    "60": (60, 1),
}


class RationalTime(BaseModel):
    """Exact rational time representation avoiding floating-point drift."""

    value: int
    rate_num: int = Field(gt=0)
    rate_den: int = Field(default=1, gt=0)

    @property
    def rate(self) -> Fraction:
        return Fraction(self.rate_num, self.rate_den)

    def to_fraction(self) -> Fraction:
        """Exact time in seconds as a Python Fraction."""
        return Fraction(self.value * self.rate_den, self.rate_num)

    def to_seconds(self) -> float:
        return float(self.to_fraction())

    def to_frames(self) -> int:
        return self.value

    def rescaled(self, rate_num: int, rate_den: int = 1) -> "RationalTime":
        """Convert to a different rational rate, rounding to nearest integer tick."""
        target_rate = Fraction(rate_num, rate_den)
        new_val = round(self.to_fraction() * target_rate)
        return RationalTime(value=int(new_val), rate_num=rate_num, rate_den=rate_den)

    @classmethod
    def from_seconds(cls, seconds: float | Fraction, rate_num: int = 30, rate_den: int = 1) -> "RationalTime":
        sec_frac = seconds if isinstance(seconds, Fraction) else Fraction(str(seconds))
        ticks = round(sec_frac * Fraction(rate_num, rate_den))
        return cls(value=int(ticks), rate_num=rate_num, rate_den=rate_den)

    @classmethod
    def from_fps_preset(cls, frames: int, preset: str) -> "RationalTime":
        if preset not in FPS_PRESETS:
            raise ValueError(f"Unsupported FPS preset '{preset}'. Valid: {list(FPS_PRESETS)}")
        num, den = FPS_PRESETS[preset]
        return cls(value=frames, rate_num=num, rate_den=den)

    def __add__(self, other: "RationalTime") -> "RationalTime":
        total = self.to_fraction() + other.to_fraction()
        return RationalTime.from_seconds(total, self.rate_num, self.rate_den)

    def __sub__(self, other: "RationalTime") -> "RationalTime":
        diff = self.to_fraction() - other.to_fraction()
        return RationalTime.from_seconds(diff, self.rate_num, self.rate_den)

    def __lt__(self, other: "RationalTime") -> bool:
        return self.to_fraction() < other.to_fraction()

    def __le__(self, other: "RationalTime") -> bool:
        return self.to_fraction() <= other.to_fraction()

    def __gt__(self, other: "RationalTime") -> bool:
        return self.to_fraction() > other.to_fraction()

    def __ge__(self, other: "RationalTime") -> bool:
        return self.to_fraction() >= other.to_fraction()


class TimeRange(BaseModel):
    """Exact rational time interval."""

    start: RationalTime
    duration: RationalTime

    @property
    def end(self) -> RationalTime:
        return self.start + self.duration

    def overlaps(self, other: "TimeRange") -> bool:
        return self.start < other.end and other.start < self.end


class Keyframe(BaseModel):
    """Keyframe animation point for an effect or clip property."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    parameter: str
    time: RationalTime
    value: float
    interpolation: Literal["linear", "step", "ease_in", "ease_out", "ease_in_out", "bezier"] = "linear"


class Effect(BaseModel):
    """Extensible effect node attached to a clip or track."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    effect_type: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    order: int = 0
    enabled: bool = True
    keyframes: list[Keyframe] = Field(default_factory=list)


# Distinguishes effects supported by the canonical schema vs currently executable by FFmpeg renderer.
PHASE_02_EXECUTABLE_EFFECTS: set[str] = {"fade_in", "fade_out", "volume", "scale", "crop"}
PHASE_06_EXECUTABLE_EFFECTS: set[str] = PHASE_02_EXECUTABLE_EFFECTS | {
    "color_correction",
    "color_grade",
    "lut_3d",
    "keyframed_zoom",
    "keyframed_opacity",
    "stabilize",
    "freeze_frame",
    "text_overlay",
    "audio_loudnorm",
    "audio_pan",
}
PHASE_07_EXECUTABLE_EFFECTS: set[str] = PHASE_06_EXECUTABLE_EFFECTS | {
    "tracked_text",
}
KNOWN_SCHEMA_EFFECTS: set[str] = PHASE_07_EXECUTABLE_EFFECTS | {
    "gaussian_blur",
    "chroma_key",
    "speed_ramp",
}


class TransformParams(BaseModel):
    """Spatial transform parameters for video/graphics clips."""

    x: float = 0.0
    y: float = 0.0
    scale_x: float = Field(default=1.0, gt=0.0)
    scale_y: float = Field(default=1.0, gt=0.0)
    rotation_deg: float = 0.0


class CropParams(BaseModel):
    """Normalized or pixel crop margins."""

    top: float = Field(default=0.0, ge=0.0)
    bottom: float = Field(default=0.0, ge=0.0)
    left: float = Field(default=0.0, ge=0.0)
    right: float = Field(default=0.0, ge=0.0)


class Clip(BaseModel):
    """Canonical clip placed on a timeline track."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    asset_id: str | None = None
    source_path: str
    source_in: RationalTime
    source_out: RationalTime
    timeline_start: RationalTime
    speed: float = Field(default=1.0, gt=0.0, le=16.0)
    reverse: bool = False
    transform: TransformParams = Field(default_factory=TransformParams)
    crop: CropParams = Field(default_factory=CropParams)
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    volume: float = Field(default=1.0, ge=0.0, le=4.0)
    audio_channel_map: list[int] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    effects: list[Effect] = Field(default_factory=list)
    linked_group_id: str | None = None
    nested_timeline_id: str | None = None

    @model_validator(mode="after")
    def _validate_source_range(self) -> "Clip":
        if self.source_out <= self.source_in:
            raise ValueError("Clip source_out must be strictly greater than source_in.")
        if self.timeline_start.value < 0:
            raise ValueError("Clip timeline_start cannot be negative.")
        return self

    @property
    def source_duration(self) -> RationalTime:
        return self.source_out - self.source_in

    @property
    def timeline_duration(self) -> RationalTime:
        scaled = self.source_duration.to_fraction() / Fraction(str(self.speed))
        return RationalTime.from_seconds(scaled, self.timeline_start.rate_num, self.timeline_start.rate_den)

    @property
    def timeline_end(self) -> RationalTime:
        return self.timeline_start + self.timeline_duration


class Transition(BaseModel):
    """Transition between two clips on the same track."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    transition_type: Literal["crossfade", "dip_to_black", "wipe", "audio_crossfade"] = "crossfade"
    duration: RationalTime
    outgoing_clip_id: str
    incoming_clip_id: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class Track(BaseModel):
    """Ordered track within a timeline."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    kind: Literal["video", "audio", "subtitle", "graphics"]
    order: int = 0
    visible: bool = True
    muted: bool = False
    solo: bool = False
    locked: bool = False
    clips: list[Clip] = Field(default_factory=list)
    transitions: list[Transition] = Field(default_factory=list)


class Marker(BaseModel):
    """Timeline marker for beats, scenes, or notes."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    time: RationalTime
    color: str = "blue"
    note: str = ""


class Timeline(BaseModel):
    """Canonical multi-track timeline."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str = "Main Timeline"
    schema_version: str = TIMELINE_SCHEMA_VERSION
    frame_rate_num: int = Field(default=30, gt=0)
    frame_rate_den: int = Field(default=1, gt=0)
    width: int = Field(default=1920, gt=0)
    height: int = Field(default=1080, gt=0)
    tracks: list[Track] = Field(default_factory=list)
    markers: list[Marker] = Field(default_factory=list)

    @property
    def frame_rate_float(self) -> float:
        return round(self.frame_rate_num / self.frame_rate_den, 4)

    @property
    def duration(self) -> RationalTime:
        max_end = RationalTime(value=0, rate_num=self.frame_rate_num, rate_den=self.frame_rate_den)
        for track in self.tracks:
            for clip in track.clips:
                end = clip.timeline_end
                if end > max_end:
                    max_end = end.rescaled(self.frame_rate_num, self.frame_rate_den)
        return max_end


class MediaReference(BaseModel):
    """Project-level reference to an imported or generated media asset."""

    asset_id: str
    file_path: str
    media_type: str
    duration_seconds: float | None = None
    proxy_path: str | None = None


class OutputSettings(BaseModel):
    """Target render output settings."""

    width: int = Field(default=1920, gt=0)
    height: int = Field(default=1080, gt=0)
    frame_rate_num: int = Field(default=30, gt=0)
    frame_rate_den: int = Field(default=1, gt=0)
    codec: Literal["h264", "hevc"] = "h264"
    quality_crf: int = Field(default=20, ge=0, le=51)
    audio_bitrate: str = "192k"
    prefer_hardware: bool = True


class OperationRecord(BaseModel):
    """Structured audit record for a timeline/project mutation."""

    operation_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    action: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)


class Project(BaseModel):
    """Top-level RAIN project container."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    schema_version: str = TIMELINE_SCHEMA_VERSION
    project_version: int = 1
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    metadata: dict[str, Any] = Field(default_factory=dict)
    settings: dict[str, Any] = Field(default_factory=dict)
    media_references: list[MediaReference] = Field(default_factory=list)
    output_settings: OutputSettings = Field(default_factory=OutputSettings)
    timelines: list[Timeline] = Field(default_factory=list)
    active_timeline_id: str | None = None
    operation_history: list[OperationRecord] = Field(default_factory=list)

    def get_active_timeline(self) -> Timeline:
        if not self.timelines:
            raise ValueError("Project has no timelines.")
        if self.active_timeline_id:
            for tl in self.timelines:
                if tl.id == self.active_timeline_id:
                    return tl
        return self.timelines[0]
