"""Versioned Pydantic v2 schemas for RAIN Voice Intelligence (Phase 08)."""

from __future__ import annotations

import uuid
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class VoiceProfile(BaseModel):
    """Responsible voice profile with explicit license, authorization, and backend status."""

    voice_id: str
    display_name: str
    backend: str
    languages: list[str] = Field(default_factory=lambda: ["en"])
    supported_styles: list[str] = Field(default_factory=lambda: ["neutral"])
    is_synthetic: bool = True
    consent_verified: bool = True
    license: str
    commercial_use_allowed: bool = True
    status: Literal["VERIFIED", "BLOCKED", "UNVERIFIED"] = "BLOCKED"
    status_reason: str = ""


class NarrationSegment(BaseModel):
    """Timed narration segment linked to a script scene."""

    segment_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    scene_id: str
    text: str
    normalized_text: str = ""
    language: Literal["en", "hi", "hinglish"] = "en"
    target_start_sec: float = Field(ge=0.0)
    target_duration_sec: float = Field(gt=0.0)
    estimated_speaking_sec: float = Field(gt=0.0)
    measured_duration_sec: float | None = None
    audio_path: str | None = None
    tone: str = "calm"
    pause_after_sec: float = Field(default=0.25, ge=0.0)


class SpeechSynthesisRequest(BaseModel):
    """Typed TTS synthesis request."""

    text: str
    language: Literal["en", "hi", "hinglish"] = "en"
    voice_id: str
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    style: str = "neutral"
    output_path: str


class SpeechSynthesisResult(BaseModel):
    """Result from a TTS provider (never fabricated when blocked)."""

    output_path: str
    voice_id: str
    backend: str
    duration_seconds: float = Field(ge=0.0)
    sample_rate: int = Field(gt=0)
    is_synthetic: bool = True
    warnings: list[str] = Field(default_factory=list)


class WordTimestamp(BaseModel):
    """Word-level speech recognition timing."""

    word: str
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(ge=0.0)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class SpeechTranscript(BaseModel):
    """Untrusted speech-to-text transcript grounded to an audio asset."""

    asset_id: str
    language: str
    backend: str
    has_word_timestamps: bool = False
    segments: list["SubtitleSegment"] = Field(default_factory=list)
    words: list[WordTimestamp] = Field(default_factory=list)
    untrusted_data: bool = True


class SubtitleSegment(BaseModel):
    """Subtitle/caption cue with strict timing validation."""

    index: int = Field(ge=1)
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(gt=0.0)
    text: str
    language: str = "en"

    @model_validator(mode="after")
    def _check_times(self) -> "SubtitleSegment":
        if self.end_sec <= self.start_sec:
            raise ValueError("SubtitleSegment end_sec must exceed start_sec.")
        return self


class DubbingPlan(BaseModel):
    """Multilingual dubbing alignment plan (distinguishes timing alignment from visual lip-sync)."""

    project_id: str
    source_language: str
    target_language: str
    segments: list[NarrationSegment] = Field(default_factory=list)
    lip_sync_visual_enabled: bool = False
    lip_sync_note: str = "Timing-aligned audio dubbing only; visual mouth-motion lip-sync is UNVERIFIED/BLOCKED."
