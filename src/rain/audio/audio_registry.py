"""Audio & Source-Separation Model Capability Registry (Phase 08)."""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class AudioModelSpec(BaseModel):
    """Metadata, licensing, hardware fit, and real verification status for an audio backend."""

    model_id: str
    display_name: str
    task: Literal[
        "signal_analysis",
        "audio_restoration",
        "source_separation",
        "beat_detection",
        "procedural_synth",
        "mixing_mastering",
        "time_pitch",
    ]
    backend: str
    is_ai_model: bool
    source_url: str
    revision: str = "n/a"
    download_size_mb: float = 0.0
    estimated_ram_mb: float = 48.0
    software_license: str
    weight_license: str
    commercial_use_allowed: bool
    required_packages: list[str] = Field(default_factory=list)
    weights_path: str | None = None
    status: Literal["VERIFIED", "PARTIAL", "BLOCKED", "UNVERIFIED"] = "UNVERIFIED"
    status_reason: str = ""


class AudioModelRegistry:
    """Dynamically probes installed audio DSP & AI packages without downloading weights."""

    def __init__(self, models_root: Path | None = None) -> None:
        self.models_root = models_root or Path("models/audio")
        self._specs: list[AudioModelSpec] = self._build_catalog()
        self.refresh_status()

    def _build_catalog(self) -> list[AudioModelSpec]:
        return [
            AudioModelSpec(
                model_id="ffmpeg_audio_dsp",
                display_name="FFmpeg 9.0 Audio DSP (loudnorm, afftdn, acompressor, alimiter, sidechaincompress)",
                task="mixing_mastering",
                backend="ffmpeg",
                is_ai_model=False,
                source_url="https://ffmpeg.org/",
                software_license="GPL-3.0",
                weight_license="N/A (deterministic DSP)",
                commercial_use_allowed=True,
                required_packages=[],
                estimated_ram_mb=64.0,
            ),
            AudioModelSpec(
                model_id="scipy_numpy_beat_analysis",
                display_name="SciPy + NumPy Spectral Flux Beat & Signal Analyzer",
                task="beat_detection",
                backend="scipy_numpy",
                is_ai_model=False,
                source_url="https://scipy.org/",
                software_license="BSD-3-Clause",
                weight_license="N/A (deterministic DSP)",
                commercial_use_allowed=True,
                required_packages=["numpy", "scipy"],
                estimated_ram_mb=48.0,
            ),
            AudioModelSpec(
                model_id="procedural_sound_synth",
                display_name="RAIN Deterministic Procedural Sound & SFX Synthesizer",
                task="procedural_synth",
                backend="numpy_scipy",
                is_ai_model=False,
                source_url="local",
                software_license="MIT",
                weight_license="N/A (mathematical synthesis)",
                commercial_use_allowed=True,
                required_packages=["numpy", "scipy"],
                estimated_ram_mb=32.0,
            ),
            AudioModelSpec(
                model_id="deepfilternet3",
                display_name="DeepFilterNet3 AI Speech Denoiser",
                task="audio_restoration",
                backend="deepfilternet",
                is_ai_model=True,
                source_url="https://github.com/Rikorose/DeepFilterNet",
                revision="v0.5.6",
                download_size_mb=42.0,
                estimated_ram_mb=350.0,
                software_license="MIT / Apache-2.0",
                weight_license="MIT / Apache-2.0",
                commercial_use_allowed=True,
                required_packages=["df"],
                weights_path="DeepFilterNet3.tar.gz",
            ),
            AudioModelSpec(
                model_id="htdemucs",
                display_name="Hybrid Transformer Demucs (4-Stem Source Separation)",
                task="source_separation",
                backend="demucs",
                is_ai_model=True,
                source_url="https://github.com/facebookresearch/demucs",
                revision="v4.0.1",
                download_size_mb=85.0,
                estimated_ram_mb=1200.0,
                software_license="MIT",
                weight_license="MIT",
                commercial_use_allowed=True,
                required_packages=["demucs"],
                weights_path="htdemucs.th",
            ),
        ]

    def refresh_status(self) -> None:
        has_ffmpeg = shutil.which("ffmpeg") is not None
        for spec in self._specs:
            if spec.backend == "ffmpeg" and not has_ffmpeg:
                # Check if winget ffmpeg exists via hardware probe fallback
                from rain.system.hardware import detect_ffmpeg

                if not detect_ffmpeg().available:
                    spec.status = "BLOCKED"
                    spec.status_reason = "FFmpeg binary not available."
                    continue
            missing = [p for p in spec.required_packages if importlib.util.find_spec(p) is None]
            if missing:
                spec.status = "BLOCKED"
                spec.status_reason = f"Missing package(s): {', '.join(missing)} (requires user approval to install)."
                continue
            if spec.weights_path and not (self.models_root / spec.weights_path).is_file():
                spec.status = "BLOCKED"
                spec.status_reason = f"Model weights not downloaded ({self.models_root / spec.weights_path}); requires approval."
                continue
            spec.status = "VERIFIED"
            spec.status_reason = "Runtime and required assets available locally."

    def list_models(self) -> list[AudioModelSpec]:
        return list(self._specs)

    def get_model(self, model_id: str) -> AudioModelSpec | None:
        return next((s for s in self._specs if s.model_id == model_id), None)
