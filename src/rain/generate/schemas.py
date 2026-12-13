"""Versioned Pydantic v2 schemas for RAIN Generative & Hybrid Production (Phase 10)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

GenerationModality = Literal[
    "TEXT_TO_IMAGE",
    "IMAGE_TO_IMAGE",
    "IMAGE_TO_VIDEO",
    "TEXT_TO_VIDEO",
    "IMAGE_INPAINTING",
    "IMAGE_OUTPAINTING",
    "BACKGROUND_GENERATION",
    "AUDIO_GENERATION",
    "MUSIC_GENERATION",
    "SOUND_EFFECT_GENERATION",
    "IMAGE_UPSCALING",
    "VIDEO_ENHANCEMENT",
    "FRAME_INTERPOLATION",
    "PROCEDURAL_GENERATION",
]

ProviderStatus = Literal["VERIFIED", "PARTIAL", "BLOCKED", "UNVERIFIED", "QUOTA_EXHAUSTED", "UNSUPPORTED_HARDWARE"]


class GenerationCapability(BaseModel):
    """Explicitly declared capability for a generative or procedural provider."""

    modality: GenerationModality
    is_neural_model: bool = False
    max_width: int = 1920
    max_height: int = 1080
    max_duration_seconds: float = 30.0
    supports_seed: bool = True
    supports_reference: bool = False


class GenerationProvider(BaseModel):
    """Registered generative or procedural provider with real verification & license metadata."""

    provider_id: str
    display_name: str
    category: Literal["procedural", "classical_dsp", "local_neural", "cloud_neural", "workflow_engine"]
    is_neural_model: bool = False
    capabilities: list[GenerationCapability] = Field(default_factory=list)
    software_license: str
    weight_license: str = "N/A"
    commercial_use_allowed: bool = True
    requires_external_upload: bool = False
    estimated_ram_mb: float = 64.0
    estimated_vram_mb: float = 0.0
    download_size_mb: float = 0.0
    source_url: str = ""
    status: ProviderStatus = "BLOCKED"
    status_reason: str = ""


class ReferenceAsset(BaseModel):
    """Approved reference asset for product/brand/style consistency."""

    asset_id: str
    file_path: str
    role: Literal["product", "style", "background", "character", "brand_palette"] = "product"
    authorized_for_cloud_upload: bool = False


class ControlCondition(BaseModel):
    """Conditioning signal (edge, depth, mask, bbox, color) for controlled generation."""

    control_type: Literal["edge", "depth", "pose", "mask", "bbox", "color_palette"]
    source_path: str | None = None
    strength: float = Field(default=0.75, ge=0.0, le=1.0)


class GenerationConstraints(BaseModel):
    """Resource, privacy, and zero-cost constraints for a generation request."""

    allow_paid: bool = False
    allow_external_media_upload: bool = False
    max_attempts: int = Field(default=2, ge=1, le=5)
    max_width: int = Field(default=1920, gt=0)
    max_height: int = Field(default=1080, gt=0)
    max_duration_seconds: float = Field(default=30.0, gt=0.0)


class ImageGenerationSpec(BaseModel):
    """Typed specification for image or background generation."""

    prompt: str
    negative_prompt: str = ""
    width: int = Field(default=1920, gt=0)
    height: int = Field(default=1080, gt=0)
    seed: int = 42
    style_preset: str = "studio_gradient"
    primary_rgb: tuple[int, int, int] = (24, 34, 56)
    accent_rgb: tuple[int, int, int] = (240, 195, 65)


class VideoGenerationSpec(BaseModel):
    """Typed specification for video or animated background generation."""

    prompt: str
    width: int = Field(default=1920, gt=0)
    height: int = Field(default=1080, gt=0)
    fps: float = Field(default=15.0, gt=0.0)
    duration_seconds: float = Field(default=5.0, gt=0.0)
    seed: int = 42
    primary_rgb: tuple[int, int, int] = (20, 28, 46)
    accent_rgb: tuple[int, int, int] = (240, 195, 65)
    particle_count: int = Field(default=36, ge=0, le=300)


class AudioGenerationSpec(BaseModel):
    """Typed specification for procedural or generative audio."""

    prompt: str
    kind: Literal["whoosh", "riser", "impact", "ambient_pad", "ui_click", "tone"] = "ambient_pad"
    duration_seconds: float = Field(default=4.0, gt=0.0)
    sample_rate: int = 48000


class GenerationRequest(BaseModel):
    """Unified generation request passed through ZeroCostFirewall and GenerationRouter."""

    request_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    project_id: str
    modality: GenerationModality
    provider_id: str | None = None
    model_id: str | None = None
    image_spec: ImageGenerationSpec | None = None
    video_spec: VideoGenerationSpec | None = None
    audio_spec: AudioGenerationSpec | None = None
    references: list[ReferenceAsset] = Field(default_factory=list)
    controls: list[ControlCondition] = Field(default_factory=list)
    constraints: GenerationConstraints = Field(default_factory=GenerationConstraints)


class GenerationCostReport(BaseModel):
    """Cost and firewall verification record."""

    cost_usd: float = 0.0
    classification: Literal["ZERO_LOCAL", "FREE_TIER_VERIFIED", "UNKNOWN_PRICING_BLOCKED", "PAID_MODEL_BLOCKED"]
    allowed: bool
    reason: str = ""


class AssetQualityReport(BaseModel):
    """Objective integrity & quality checks on a generated asset."""

    valid: bool
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None
    is_blank: bool = False
    mean_luma: float = 0.0
    issues: list[str] = Field(default_factory=list)


class GenerationProvenance(BaseModel):
    """Machine-readable provenance distinguishing procedural vs neural vs original media."""

    asset_id: str
    media_origin: Literal["original_user", "procedural_generated", "ai_neural_generated", "classical_enhanced"]
    provider_id: str
    model_id: str
    model_revision: str = "1.0.0"
    prompt: str
    reference_asset_ids: list[str] = Field(default_factory=list)
    seed: int | None = None
    file_sha256: str
    license: str
    reported_cost_usd: float = 0.0
    created_at_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    user_approved: bool = False


class GeneratedAsset(BaseModel):
    """Persisted generated asset record."""

    asset_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    project_id: str
    file_path: str
    modality: GenerationModality
    provenance: GenerationProvenance
    quality: AssetQualityReport


class GenerationResult(BaseModel):
    """Result from executing a GenerationRequest."""

    request_id: str
    job_id: str
    status: Literal["COMPLETED", "BLOCKED", "FAILED", "CANCELLED"]
    asset: GeneratedAsset | None = None
    cost: GenerationCostReport
    latency_seconds: float = 0.0
    error: str | None = None


class GenerationJob(BaseModel):
    """Persistent job tracking state machine."""

    job_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    project_id: str
    modality: GenerationModality
    state: Literal[
        "PENDING",
        "VALIDATING",
        "AWAITING_AUTHORIZATION",
        "QUEUED",
        "RUNNING",
        "VALIDATING_OUTPUT",
        "COMPLETED",
        "PARTIAL",
        "FAILED",
        "CANCELLED",
        "QUOTA_BLOCKED",
        "HARDWARE_BLOCKED",
        "LICENSE_BLOCKED",
    ] = "PENDING"
    attempts: int = 0
    max_attempts: int = 2
    progress: float = 0.0
    output_path: str | None = None
    error: str | None = None


class ConsistencyProfile(BaseModel):
    """Reference consistency report comparing product/brand reference against output."""

    reference_asset_id: str
    target_path: str
    histogram_similarity: float = Field(ge=0.0, le=1.0)
    mean_luma_delta: float = Field(ge=0.0)
    passed: bool
    notes: list[str] = Field(default_factory=list)


class EnhancementRequest(BaseModel):
    """Request for classical or neural image enhancement / frame interpolation."""

    input_path: str
    output_path: str
    scale_factor: int = Field(default=2, ge=1, le=4)
    sharpen_amount: float = Field(default=0.4, ge=0.0, le=2.0)


class RegenerationRequest(BaseModel):
    """Bounded regeneration request."""

    job_id: str
    new_seed: int | None = None
    prompt_override: str | None = None
