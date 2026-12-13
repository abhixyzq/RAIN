"""Voice & Speech Recognition Model Registry (Zero-Cost & Approval-Gated)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from rain.core.config import RainSettings
from rain.voice.schemas import VoiceProfile


class SpeechModelSpec(BaseModel):
    """Metadata, licensing, and real runtime verification status for TTS/STT models."""

    model_id: str
    display_name: str
    task: Literal["tts", "stt"]
    backend: str
    source_url: str
    revision: str = "main"
    download_size_mb: float = 0.0
    estimated_ram_mb: float = 256.0
    languages: list[str] = Field(default_factory=list)
    software_license: str
    weight_license: str
    commercial_use_allowed: bool = True
    required_packages: list[str] = Field(default_factory=list)
    weights_path: str | None = None
    requires_external_upload: bool = False
    status: Literal["VERIFIED", "BLOCKED", "UNVERIFIED"] = "BLOCKED"
    status_reason: str = ""


class VoiceRegistry:
    """Manages TTS/STT backends and responsible voice profiles without downloading weights."""

    def __init__(self, models_root: Path | None = None, settings: RainSettings | None = None) -> None:
        self.models_root = models_root or Path("models/voice")
        self.settings = settings
        self._models = self._build_models()
        self._voices = self._build_voices()
        self.refresh_status()

    def _build_models(self) -> list[SpeechModelSpec]:
        return [
            SpeechModelSpec(
                model_id="kokoro_82m_onnx",
                display_name="Kokoro TTS 82M (Apache-2.0)",
                task="tts",
                backend="kokoro",
                source_url="https://huggingface.co/hexgrad/Kokoro-82M",
                download_size_mb=320.0,
                estimated_ram_mb=550.0,
                languages=["en", "hi"],
                software_license="Apache-2.0",
                weight_license="Apache-2.0",
                required_packages=["kokoro"],
                weights_path="kokoro-v1_0.pth",
            ),
            SpeechModelSpec(
                model_id="indic_parler_tts",
                display_name="AI4Bharat Indic Parler-TTS (Hindi / Hinglish / English)",
                task="tts",
                backend="parler_tts",
                source_url="https://huggingface.co/ai4bharat/indic-parler-tts",
                download_size_mb=2400.0,
                estimated_ram_mb=3800.0,
                languages=["hi", "en", "hinglish"],
                software_license="Apache-2.0",
                weight_license="Apache-2.0",
                required_packages=["parler_tts", "torch"],
                weights_path="indic_parler_tts",
            ),
            SpeechModelSpec(
                model_id="piper_tts_onnx",
                display_name="Piper TTS (Lightweight CPU ONNX)",
                task="tts",
                backend="piper",
                source_url="https://github.com/rhasspy/piper",
                download_size_mb=65.0,
                estimated_ram_mb=180.0,
                languages=["en", "hi"],
                software_license="MIT",
                weight_license="MIT / CC0",
                required_packages=["piper"],
                weights_path="hi_IN-pratham-medium.onnx",
            ),
            SpeechModelSpec(
                model_id="faster_whisper_small",
                display_name="Faster-Whisper Small (Local CPU/CTranslate2 STT)",
                task="stt",
                backend="faster_whisper",
                source_url="https://huggingface.co/Systran/faster-whisper-small",
                download_size_mb=460.0,
                estimated_ram_mb=950.0,
                languages=["en", "hi", "hinglish"],
                software_license="MIT",
                weight_license="MIT",
                required_packages=["faster_whisper"],
                weights_path="faster-whisper-small",
            ),
            SpeechModelSpec(
                model_id="groq_whisper_large_v3_turbo",
                display_name="Groq Whisper Large v3 Turbo (Free-Tier Cloud STT, Upload-Gated)",
                task="stt",
                backend="groq_cloud",
                source_url="https://console.groq.com/docs/speech-to-text",
                download_size_mb=0.0,
                estimated_ram_mb=32.0,
                languages=["en", "hi", "hinglish"],
                software_license="MIT (Whisper) / Groq API",
                weight_license="MIT",
                required_packages=["httpx"],
                requires_external_upload=True,
            ),
        ]

    def _build_voices(self) -> list[VoiceProfile]:
        return [
            VoiceProfile(
                voice_id="piper_hi_pratham",
                display_name="Pratham (Hindi Synthetic)",
                backend="piper",
                languages=["hi", "hinglish"],
                supported_styles=["neutral"],
                license="MIT",
            ),
            VoiceProfile(
                voice_id="kokoro_en_af_bella",
                display_name="Bella (English Synthetic)",
                backend="kokoro",
                languages=["en"],
                supported_styles=["neutral", "calm", "energetic"],
                license="Apache-2.0",
            ),
            VoiceProfile(
                voice_id="indic_parler_hi_rohit",
                display_name="Rohit (Indic Parler Hindi/Hinglish)",
                backend="parler_tts",
                languages=["hi", "hinglish", "en"],
                supported_styles=["calm", "expressive", "commercial"],
                license="Apache-2.0",
            ),
        ]

    def refresh_status(self) -> None:
        allow_upload = bool(self.settings and self.settings.allow_external_media_upload)
        for m in self._models:
            if m.requires_external_upload:
                if not allow_upload:
                    m.status = "BLOCKED"
                    m.status_reason = "Blocked by RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false privacy policy."
                else:
                    m.status = "UNVERIFIED"
                    m.status_reason = "Requires scoped per-asset upload authorization."
                continue
            missing = [p for p in m.required_packages if importlib.util.find_spec(p) is None]
            if missing:
                m.status = "BLOCKED"
                m.status_reason = f"Missing package(s): {', '.join(missing)} (requires user approval to install)."
                continue
            if m.weights_path and not (self.models_root / m.weights_path).exists():
                m.status = "BLOCKED"
                m.status_reason = f"Model weights not downloaded ({self.models_root / m.weights_path}); requires approval."
                continue
            m.status = "VERIFIED"
            m.status_reason = "Runtime and weights available locally."

        by_backend = {m.backend: m for m in self._models}
        for v in self._voices:
            bm = by_backend.get(v.backend)
            v.status = bm.status if bm else "BLOCKED"
            v.status_reason = bm.status_reason if bm else "Backend unavailable."

    def list_models(self) -> list[SpeechModelSpec]:
        return list(self._models)

    def list_voices(self) -> list[VoiceProfile]:
        return list(self._voices)
