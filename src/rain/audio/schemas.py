"""Versioned Pydantic v2 schemas for RAIN Audio Production (Phase 08)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field


class AudioAnalysisProvenance(BaseModel):
    """Distinguishes measured DSP metrics from AI inference."""

    schema_version: str = "0.8.0"
    asset_id: str
    method: str
    backend: str
    is_ai_model: bool = False


class AudioAsset(BaseModel):
    """Registered audio or music asset."""

    asset_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    file_path: str
    duration_seconds: float = Field(ge=0.0)
    sample_rate: int = Field(gt=0)
    channels: int = Field(gt=0)
    license: str = "user_owned"
    commercial_use_allowed: bool = True


class AudioEffect(BaseModel):
    """Typed, validated audio effect specification."""

    effect_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    effect_type: Literal[
        "gain",
        "volume",
        "fade_in",
        "fade_out",
        "eq",
        "highpass",
        "lowpass",
        "compressor",
        "limiter",
        "denoise",
        "deess",
        "pan",
        "reverb",
        "delay",
        "loudnorm",
        "pitch_shift",
        "time_stretch",
    ]
    parameters: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True


class AudioAutomation(BaseModel):
    """Keyframe automation curve for an audio parameter."""

    parameter: Literal["volume", "pan", "lowpass_hz", "reverb_mix"]
    times_sec: list[float] = Field(default_factory=list)
    values: list[float] = Field(default_factory=list)
    interpolation: Literal["linear", "step", "smooth"] = "linear"


class AudioClip(BaseModel):
    """Audio clip placed on a mixing track."""

    clip_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    asset_path: str
    timeline_start_sec: float = Field(ge=0.0)
    duration_sec: float = Field(gt=0.0)
    gain_db: float = Field(default=0.0, ge=-60.0, le=24.0)
    pan: float = Field(default=0.0, ge=-1.0, le=1.0)
    effects: list[AudioEffect] = Field(default_factory=list)
    automation: list[AudioAutomation] = Field(default_factory=list)


class AudioTrack(BaseModel):
    """Logical audio mixing track."""

    track_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str
    role: Literal["dialogue", "narration", "music", "sfx", "ambient"]
    bus_id: str = "master"
    gain_db: float = Field(default=0.0, ge=-60.0, le=24.0)
    pan: float = Field(default=0.0, ge=-1.0, le=1.0)
    muted: bool = False
    solo: bool = False
    clips: list[AudioClip] = Field(default_factory=list)


class AudioBus(BaseModel):
    """Sub-mix or master bus."""

    bus_id: str
    name: str
    gain_db: float = 0.0
    effects: list[AudioEffect] = Field(default_factory=list)


class AudioSignalReport(BaseModel):
    """Measured audio signal properties (no subjective quality claims)."""

    asset_id: str
    duration_seconds: float = Field(ge=0.0)
    sample_rate: int = Field(gt=0)
    channels: int = Field(gt=0)
    peak_dbfs: float
    rms_dbfs: float
    integrated_lufs: float | None = None
    dynamic_range_db: float = Field(ge=0.0)
    clipping_samples: int = Field(ge=0)
    silence_intervals: list[tuple[float, float]] = Field(default_factory=list)
    noise_floor_dbfs: float
    spectral_centroid_hz: float = Field(ge=0.0)
    stereo_balance: float = Field(default=0.0, ge=-1.0, le=1.0)
    provenance: AudioAnalysisProvenance


class BeatEvent(BaseModel):
    """Detected musical onset or beat."""

    timestamp_sec: float = Field(ge=0.0)
    strength: float = Field(ge=0.0, le=1.0)
    is_downbeat: bool = False


class MusicAnalysis(BaseModel):
    """Measured tempo, beats, and energy curve."""

    asset_id: str
    duration_seconds: float
    estimated_bpm: float | None = None
    bpm_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    beats: list[BeatEvent] = Field(default_factory=list)
    silence_intervals: list[tuple[float, float]] = Field(default_factory=list)
    energy_segments: list[dict[str, float]] = Field(default_factory=list)


class MusicLibraryEntry(BaseModel):
    """Approved music library record with explicit licensing."""

    track_id: str
    title: str
    file_path: str
    duration_seconds: float
    bpm: float | None = None
    mood_tags: list[str] = Field(default_factory=list)
    genre: str = "ambient"
    license: str
    attribution_required: bool = False
    commercial_use_allowed: bool = True
    approved_for_project: bool = True


class SoundEffectEvent(BaseModel):
    """Scheduled sound-design event at an exact timeline timestamp."""

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    kind: Literal["tone", "ambient_pad", "whoosh", "riser", "impact", "ui_click", "asset"]
    timestamp_sec: float = Field(ge=0.0)
    duration_sec: float = Field(gt=0.0)
    gain_db: float = Field(default=-6.0, ge=-40.0, le=12.0)
    file_path: str | None = None


class AudioMixPlan(BaseModel):
    """Editable multi-track audio mix specification."""

    project_id: str
    tracks: list[AudioTrack] = Field(default_factory=list)
    buses: list[AudioBus] = Field(default_factory=list)
    ducking_enabled: bool = True
    ducking_target_db: float = Field(default=-10.0, ge=-30.0, le=0.0)
    sample_rate: int = 48000


class AudioMasteringReport(BaseModel):
    """Verified pre/post-mastering loudness & peak report."""

    output_path: str
    target_lufs: float
    target_true_peak_dbtp: float
    measured_lufs: float | None = None
    measured_peak_dbfs: float
    within_tolerance: bool
    processing_chain: list[str] = Field(default_factory=list)
