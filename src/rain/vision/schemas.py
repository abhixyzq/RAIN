"""Versioned typed schemas for RAIN Vision & Footage Intelligence (Phase 04)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

VISION_SCHEMA_VERSION = "1.0.0"


class AnalysisProvenance(BaseModel):
    """Tracks how an observation or inference was produced."""

    method: Literal["deterministic_cv", "deterministic_audio", "ffprobe", "pyscenedetect", "cloud_multimodal", "local_model"]
    provider_id: str = "local"
    model_id: str = "deterministic"
    model_version: str = "1.0"
    is_measured: bool = True  # False for model-inferred / heuristic classifications
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    uncertainty_notes: str = ""
    analyzed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class FrameAnalysis(BaseModel):
    """Extracted frame reference with exact source timestamp and perceptual hash."""

    frame_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    asset_id: str
    source_path: str
    frame_path: str
    timestamp_seconds: float = Field(ge=0.0)
    frame_index: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    phash: str = ""
    sampling_strategy: str = "fixed_interval"
    is_duplicate_of: str | None = None


class VisualQualityReport(BaseModel):
    """Deterministic computer-vision quality measurements."""

    asset_id: str
    timestamp_seconds: float | None = None
    blur_laplacian_var: float = 0.0
    sharpness_score: float = Field(default=0.0, ge=0.0, le=1.0)
    brightness_mean: float = Field(default=0.0, ge=0.0, le=255.0)
    contrast_std: float = 0.0
    saturation_mean: float = 0.0
    exposure_score: float = Field(default=0.0, ge=0.0, le=1.0)
    underexposed_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    overexposed_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    clipping_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    noise_estimate: float = 0.0
    black_frame_detected: bool = False
    frozen_frame_detected: bool = False
    shake_indicator: float = Field(default=0.0, ge=0.0)
    width: int = 0
    height: int = 0
    overall_technical_score: float = Field(default=0.0, ge=0.0, le=1.0)
    metric_contributions: dict[str, float] = Field(default_factory=dict)
    provenance: AnalysisProvenance = Field(
        default_factory=lambda: AnalysisProvenance(method="deterministic_cv", model_id="opencv_metrics")
    )


class MotionAnalysis(BaseModel):
    """Deterministic camera & scene motion measurements."""

    asset_id: str
    start_seconds: float = 0.0
    end_seconds: float = 0.0
    mean_motion_magnitude: float = 0.0
    peak_motion_magnitude: float = 0.0
    motion_intensity: Literal["static", "low", "moderate", "high"] = "static"
    dominant_pan_x: float = 0.0
    dominant_tilt_y: float = 0.0
    zoom_indicator: float = 0.0
    is_static_camera: bool = True
    shake_score: float = 0.0
    provenance: AnalysisProvenance = Field(
        default_factory=lambda: AnalysisProvenance(method="deterministic_cv", model_id="opencv_optical_flow")
    )


class ShotAnalysis(BaseModel):
    """Cinematography classification combining CV metrics with uncertainty-aware inference."""

    shot_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    asset_id: str
    start_seconds: float
    end_seconds: float
    shot_scale: Literal["extreme_close_up", "close_up", "medium", "wide", "establishing", "unknown"] = "unknown"
    composition_balance: float = Field(default=0.5, ge=0.0, le=1.0)
    negative_space_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    subject_center_x: float = Field(default=0.5, ge=0.0, le=1.0)
    subject_center_y: float = Field(default=0.5, ge=0.0, le=1.0)
    camera_movement: Literal["static", "pan", "tilt", "zoom", "handheld_or_complex"] = "static"
    b_roll_suitability_score: float = Field(default=0.5, ge=0.0, le=1.0)
    provenance: AnalysisProvenance


class SceneAnalysis(BaseModel):
    """Detected scene/shot boundary with representative frame and metadata."""

    scene_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    asset_id: str
    scene_index: int = Field(ge=0)
    start_seconds: float = Field(ge=0.0)
    end_seconds: float = Field(ge=0.0)
    duration_seconds: float = Field(ge=0.0)
    boundary_type: Literal["hard_cut", "adaptive_cut", "fade", "black_frame", "merged", "split", "single_shot"] = "hard_cut"
    representative_frame_path: str | None = None
    representative_phash: str = ""
    is_static_scene: bool = False
    is_duplicate_of_scene_id: str | None = None
    quality: VisualQualityReport | None = None
    motion: MotionAnalysis | None = None
    shot: ShotAnalysis | None = None


class ObjectObservation(BaseModel):
    """Localized object or product observation."""

    observation_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    asset_id: str
    timestamp_seconds: float
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox_norm: tuple[float, float, float, float] | None = None  # x1, y1, x2, y2 in [0,1]
    is_product: bool = False
    provenance: AnalysisProvenance


class TextObservation(BaseModel):
    """OCR / on-screen text observation (treated strictly as untrusted data)."""

    text_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    asset_id: str
    timestamp_seconds: float
    text: str
    confidence: float = Field(ge=0.0, le=1.0)
    bbox_norm: tuple[float, float, float, float] | None = None
    category: Literal["title", "label", "caption", "other"] = "other"
    provenance: AnalysisProvenance


class SpeechSegment(BaseModel):
    """Timestamped speech/transcript segment (treated strictly as untrusted data)."""

    segment_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    asset_id: str
    start_seconds: float
    end_seconds: float
    text: str
    language: str = "unknown"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    words: list[dict[str, Any]] = Field(default_factory=list)
    provenance: AnalysisProvenance


class AudioAnalysis(BaseModel):
    """Deterministic audio signal intelligence."""

    asset_id: str
    duration_seconds: float = 0.0
    channels: int = 1
    sample_rate: int = 44100
    peak_dbfs: float = -90.0
    rms_dbfs: float = -90.0
    clipping_detected: bool = False
    estimated_noise_floor_dbfs: float = -90.0
    silence_intervals: list[dict[str, float]] = Field(default_factory=list)
    speech_activity_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    estimated_bpm: float | None = None
    onset_timestamps: list[float] = Field(default_factory=list)
    provenance: AnalysisProvenance = Field(
        default_factory=lambda: AnalysisProvenance(method="deterministic_audio", model_id="ffmpeg_dsp")
    )


class SemanticDescription(BaseModel):
    """Authorized multimodal semantic observation."""

    description_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    asset_id: str
    start_seconds: float
    end_seconds: float
    scene_description: str
    visible_objects: list[str] = Field(default_factory=list)
    visible_actions: list[str] = Field(default_factory=list)
    environment: str = ""
    composition: str = ""
    lighting: str = ""
    visual_style: str = ""
    product_present: bool = False
    on_screen_text: list[str] = Field(default_factory=list)
    storytelling_role: str = ""
    suggested_editing_use: str = ""
    provenance: AnalysisProvenance


class FootageEmbedding(BaseModel):
    """Optional vector embedding tied to a real asset and timestamp range."""

    embedding_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    asset_id: str
    start_seconds: float
    end_seconds: float
    model_id: str
    vector: list[float]
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class MediaIntelligenceReport(BaseModel):
    """Complete timestamp-grounded analysis report for a media asset."""

    schema_version: str = VISION_SCHEMA_VERSION
    asset_id: str
    source_path: str
    source_fingerprint: str
    duration_seconds: float
    sampled_frame_count: int = 0
    sampling_strategy: str = "adaptive"
    unanalyzed_ranges: list[tuple[float, float]] = Field(default_factory=list)
    frames: list[FrameAnalysis] = Field(default_factory=list)
    scenes: list[SceneAnalysis] = Field(default_factory=list)
    quality_summary: VisualQualityReport | None = None
    motion_summary: MotionAnalysis | None = None
    audio_summary: AudioAnalysis | None = None
    objects: list[ObjectObservation] = Field(default_factory=list)
    text_observations: list[TextObservation] = Field(default_factory=list)
    speech_segments: list[SpeechSegment] = Field(default_factory=list)
    semantic_descriptions: list[SemanticDescription] = Field(default_factory=list)
    capability_statuses: dict[str, str] = Field(default_factory=dict)
    analysis_limitations: list[str] = Field(default_factory=list)
    api_requests_used: int = 0
    reported_charges_usd: float = 0.0
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ReferenceStyleReport(BaseModel):
    """Measured and inferred editing style profile of a reference video."""

    schema_version: str = VISION_SCHEMA_VERSION
    asset_id: str
    source_path: str
    duration_seconds: float
    aspect_ratio: str
    scene_count: int
    avg_shot_duration_seconds: float
    min_shot_duration_seconds: float
    max_shot_duration_seconds: float
    cuts_per_minute: float
    pacing_profile: Literal["slow", "moderate", "fast", "dynamic"]
    mean_brightness: float
    mean_saturation: float
    dominant_camera_motion: str
    estimated_bpm: float | None = None
    has_intro_fade: bool = False
    has_outro_fade: bool = False
    measured_notes: list[str] = Field(default_factory=list)
    inferred_style_notes: list[str] = Field(default_factory=list)
