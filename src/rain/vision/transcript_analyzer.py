"""Speech and Transcript Intelligence interfaces (privacy-gated & injection-sanitized)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from rain.ai.guardian import sanitize_untrusted_text
from rain.vision.privacy_gateway import MultimodalPrivacyGateway
from rain.vision.schemas import SpeechSegment


class SpeechTranscriptionBackend(ABC):
    """Interface for local (Faster-Whisper) or authorized cloud (Groq Whisper) STT."""

    @property
    @abstractmethod
    def backend_name(self) -> str:
        """STT backend identifier."""

    @abstractmethod
    def is_available(self) -> bool:
        """Return True when runtime/credentials are ready."""

    @abstractmethod
    def transcribe(
        self,
        audio_path: Path,
        *,
        project_id: str,
        asset_id: str,
        language: str | None = None,
    ) -> list[SpeechSegment]:
        """Transcribe audio into sanitized, timestamped SpeechSegments."""


class GroqWhisperPlaceholderBackend(SpeechTranscriptionBackend):
    """Privacy-gated Groq Whisper STT interface (blocked unless external audio upload is authorized)."""

    def __init__(self, privacy_gateway: MultimodalPrivacyGateway) -> None:
        self.privacy_gateway = privacy_gateway

    @property
    def backend_name(self) -> str:
        return "groq_whisper"

    def is_available(self) -> bool:
        return self.privacy_gateway.settings.allow_external_media_upload

    def transcribe(
        self,
        audio_path: Path,
        *,
        project_id: str,
        asset_id: str,
        language: str | None = None,
    ) -> list[SpeechSegment]:
        self.privacy_gateway.authorize_transfer(
            project_id=project_id,
            asset_id=asset_id,
            provider_id="groq",
            operation="speech_transcription",
            media_type="audio_chunk",
            estimated_bytes=audio_path.stat().st_size if audio_path.is_file() else 0,
        )
        raise NotImplementedError("Groq Whisper multipart upload execution is scheduled for Phase 04+/Audio phase.")


def sanitize_speech_segment(seg: SpeechSegment) -> SpeechSegment:
    """Treat all recognized speech transcripts as untrusted data."""
    seg.text = sanitize_untrusted_text(seg.text)
    return seg
