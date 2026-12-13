"""Extensible Speech-to-Text Provider Interface & Transcript Injection Sanitizer."""

from __future__ import annotations

import re

from rain.voice.schemas import SpeechTranscript
from rain.voice.voice_registry import VoiceRegistry

_INJECTION_RE = re.compile(r"(ignore\s+previous|system\s*:|<\s*script|;\s*rm\s|&&|\|\|)", re.IGNORECASE)


class SttRuntimeUnavailableError(RuntimeError):
    """Raised explicitly when local STT is not installed or cloud upload is blocked."""


def sanitize_transcript_text(text: str) -> str:
    """Treat recognized speech as untrusted data and strip injection directives."""
    cleaned = "".join(ch for ch in text if ch.isprintable() and ch not in {"\x00"})
    return _INJECTION_RE.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", cleaned).strip()


def check_stt_availability(registry: VoiceRegistry | None = None) -> dict[str, str]:
    reg = registry or VoiceRegistry()
    return {m.model_id: m.status for m in reg.list_models() if m.task == "stt"}


def require_stt_backend(model_id: str = "faster_whisper_small", registry: VoiceRegistry | None = None) -> SpeechTranscript:
    reg = registry or VoiceRegistry()
    spec = next((m for m in reg.list_models() if m.model_id == model_id), None)
    raise SttRuntimeUnavailableError(
        f"Speech recognition BLOCKED for '{model_id}': {spec.status_reason if spec else 'Not registered'}"
    )
