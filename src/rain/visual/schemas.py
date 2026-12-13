"""Versioned Pydantic v2 schemas for RAIN Visual Intelligence (Phase 07)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class BoundingBox(BaseModel):
    """Pixel-space bounding box [x, y, width, height] with normalized helpers."""

    x: float = Field(ge=0.0)
    y: float = Field(ge=0.0)
    width: float = Field(gt=0.0)
    height: float = Field(gt=0.0)
    frame_width: int = Field(gt=0)
    frame_height: int = Field(gt=0)

    @property
    def x2(self) -> float:
        return self.x + self.width

    @property
    def y2(self) -> float:
        return self.y + self.height

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.width / 2.0, self.y + self.height / 2.0)

    @property
    def area(self) -> float:
        return self.width * self.height

    def iou(self, other: "BoundingBox") -> float:
        ix1 = max(self.x, other.x)
        iy1 = max(self.y, other.y)
        ix2 = min(self.x2, other.x2)
        iy2 = min(self.y2, other.y2)
        inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
        union = self.area + other.area - inter
        return inter / union if union > 0.0 else 0.0


class VisualAnalysisProvenance(BaseModel):
    """Explicit provenance distinguishing classical CV from AI inference."""

    schema_version: str = "0.7.0"
    asset_id: str
    timestamp_sec: float = Field(ge=0.0)
    method: str
    model_id: str
    backend: str
    is_ai_model: bool = False
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class ObjectDetection(BaseModel):
    """Frame-level object detection observation."""

    detection_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: BoundingBox
    provenance: VisualAnalysisProvenance
    attributes: dict[str, Any] = Field(default_factory=dict)


class TrackingConfidence(BaseModel):
    """Per-frame or aggregate tracking confidence metrics."""

    mean_confidence: float = Field(ge=0.0, le=1.0)
    min_confidence: float = Field(ge=0.0, le=1.0)
    continuity_ratio: float = Field(ge=0.0, le=1.0)
    jitter_px: float = Field(default=0.0, ge=0.0)


class OcclusionEvent(BaseModel):
    """Recorded interval where a tracked object was lost or occluded."""

    track_id: str
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(ge=0.0)
    reason: str = "lost_detection"

    @model_validator(mode="after")
    def _check_order(self) -> "OcclusionEvent":
        if self.end_sec < self.start_sec:
            raise ValueError("OcclusionEvent end_sec cannot precede start_sec.")
        return self


class TrackedFrameBox(BaseModel):
    """Timestamped bounding box within an ObjectTrack."""

    timestamp_sec: float = Field(ge=0.0)
    frame_index: int = Field(ge=0)
    bbox: BoundingBox
    confidence: float = Field(ge=0.0, le=1.0)


class ObjectTrack(BaseModel):
    """Temporal multi-object track across a video clip."""

    track_id: str
    asset_id: str
    label: str
    frames: list[TrackedFrameBox] = Field(default_factory=list)
    occlusions: list[OcclusionEvent] = Field(default_factory=list)
    tracking_confidence: TrackingConfidence
    method: str = "classical_iou_appearance_mot"


class TrackingPoint(BaseModel):
    """2D feature-point trajectory generated via optical flow."""

    point_id: str
    asset_id: str
    timestamps_sec: list[float] = Field(default_factory=list)
    x_coords: list[float] = Field(default_factory=list)
    y_coords: list[float] = Field(default_factory=list)
    confidences: list[float] = Field(default_factory=list)
    lost_after_sec: float | None = None
    method: str = "lucas_kanade_pyr_lk"


class PlanarFramePose(BaseModel):
    """Per-frame homography & 4-point corner pin for planar tracking."""

    timestamp_sec: float = Field(ge=0.0)
    frame_index: int = Field(ge=0)
    corner_pins: list[list[float]]  # 4 x [x, y]
    homography_3x3: list[list[float]]
    inlier_ratio: float = Field(ge=0.0, le=1.0)
    visible: bool = True


class PlanarTrackResult(BaseModel):
    """Planar surface tracking trajectory and limitations."""

    track_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    asset_id: str
    poses: list[PlanarFramePose] = Field(default_factory=list)
    mean_inlier_ratio: float = Field(ge=0.0, le=1.0)
    limitations: list[str] = Field(default_factory=list)


class SegmentationMask(BaseModel):
    """Binary or soft segmentation mask reference (explicitly distinguishes classical vs AI)."""

    mask_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    asset_id: str
    timestamp_sec: float = Field(ge=0.0)
    mask_path: str
    label: str = "foreground"
    method: str
    is_ai_model: bool = False
    area_ratio: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)


class AlphaMatte(BaseModel):
    """Alpha matte asset reference (distinguishes binary masks from soft hair-edge mattes)."""

    matte_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    asset_id: str
    timestamp_sec: float = Field(ge=0.0)
    matte_path: str
    is_soft_alpha: bool = False
    method: str
    is_ai_model: bool = False


class MaskKeyframe(BaseModel):
    """Non-destructive rotoscoping polygon/bezier mask keyframe."""

    time_sec: float = Field(ge=0.0)
    polygon_points: list[list[float]]  # N x [x, y]
    feather_px: float = Field(default=4.0, ge=0.0)
    expand_px: float = 0.0
    inverted: bool = False


class DepthMap(BaseModel):
    """Relative depth map observation (never fabricates metric physical distance)."""

    depth_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    asset_id: str
    timestamp_sec: float = Field(ge=0.0)
    depth_path: str
    is_metric: bool = False
    is_ai_model: bool = False
    method: str
    min_relative: float = 0.0
    max_relative: float = 1.0


class SubjectProfile(BaseModel):
    """Subject summary used for subject-aware reframing and selective effects."""

    track_id: str
    label: str
    mean_area_ratio: float = Field(ge=0.0, le=1.0)
    continuity_ratio: float = Field(ge=0.0, le=1.0)


class ReframingCropFrame(BaseModel):
    """Timestamped crop window for subject-aware reframing."""

    timestamp_sec: float = Field(ge=0.0)
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    crop_width: int = Field(gt=0)
    crop_height: int = Field(gt=0)
    fallback_used: bool = False


class ReframingPlan(BaseModel):
    """Editable subject-aware reframing plan."""

    asset_id: str
    target_aspect: str
    target_width: int = Field(gt=0)
    target_height: int = Field(gt=0)
    track_id: str | None = None
    framing_mode: Literal["center", "rule_of_thirds"] = "center"
    crop_frames: list[ReframingCropFrame] = Field(default_factory=list)
    tracking_loss_frames: int = 0


class VisualEffectSpecification(BaseModel):
    """Typed, validated specification for tracked or masked visual effects."""

    effect_kind: Literal[
        "tracked_text",
        "tracked_overlay",
        "subject_reframe",
        "selective_background_desaturate",
        "selective_background_blur",
        "selective_background_darken",
        "background_replace",
        "chroma_key",
        "depth_blur",
        "planar_overlay",
    ]
    track_id: str | None = None
    mask_path: str | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)


class OcrObservation(BaseModel):
    """Untrusted on-screen OCR observation grounded to asset and timestamp."""

    asset_id: str
    timestamp_sec: float = Field(ge=0.0)
    text: str
    language_hint: str = "unknown"
    confidence: float = Field(ge=0.0, le=1.0)
    bbox: BoundingBox | None = None
    backend: str
    untrusted_data: bool = True
