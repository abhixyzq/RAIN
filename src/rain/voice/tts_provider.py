"""Extensible Text-to-Speech Provider Interface (Never fabricates unavailable synthesis)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from rain.voice.schemas import SpeechSynthesisRequest, SpeechSynthesisResult
from rain.voice.voice_registry import VoiceRegistry


class TtsRuntimeUnavailableError(RuntimeError):
    """Raised explicitly when no approved local/free TTS model is installed."""


class BaseTtsProvider(ABC):
    """Abstract TTS provider contract."""

    backend_id: str

    @abstractmethod
    def is_available(self) -> bool:
        ...

    @abstractmethod
    def synthesize(self, request: SpeechSynthesisRequest) -> SpeechSynthesisResult:
        ...


class RegistryGatedTtsProvider(BaseTtsProvider):
    """Dispatches to installed TTS backend or fails closed with clear blocker."""

    backend_id = "registry_gated_tts"

    def __init__(self, registry: VoiceRegistry | None = None) -> None:
        self.registry = registry or VoiceRegistry()

    def is_available(self) -> bool:
        return any(m.task == "tts" and m.status == "VERIFIED" for m in self.registry.list_models())

    def synthesize(self, request: SpeechSynthesisRequest) -> SpeechSynthesisResult:
        voices = {v.voice_id: v for v in self.registry.list_voices()}
        vp = voices.get(request.voice_id)
        if vp is None or vp.status != "VERIFIED":
            reason = vp.status_reason if vp else "Unknown voice_id"
            raise TtsRuntimeUnavailableError(
                f"TTS synthesis BLOCKED for voice '{request.voice_id}': {reason}"
            )
        raise TtsRuntimeUnavailableError(
            f"TTS backend '{vp.backend}' execution adapter requires installed model weights."
        )
