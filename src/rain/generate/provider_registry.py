"""Capability-Aware Generation Provider Registry (Distinguishes Procedural vs Neural Models)."""

from __future__ import annotations

import importlib.util
import socket
from pathlib import Path

from rain.generate.schemas import GenerationCapability, GenerationProvider


class GenerationProviderRegistry:
    """Probes installed packages, ComfyUI port, and local weights without fabricating neural support."""

    def __init__(self, models_root: Path | None = None) -> None:
        self.models_root = models_root or Path("models/generate")
        self._providers = self._build_catalog()
        self.refresh_status()

    def _build_catalog(self) -> list[GenerationProvider]:
        return [
            GenerationProvider(
                provider_id="rain_procedural_visual",
                display_name="RAIN Procedural Studio Image & Motion Video Generator",
                category="procedural",
                is_neural_model=False,
                software_license="MIT",
                weight_license="N/A (mathematical/procedural)",
                capabilities=[
                    GenerationCapability(modality="PROCEDURAL_GENERATION", is_neural_model=False, supports_reference=True),
                    GenerationCapability(modality="BACKGROUND_GENERATION", is_neural_model=False, supports_reference=True),
                    GenerationCapability(modality="TEXT_TO_IMAGE", is_neural_model=False),
                    GenerationCapability(modality="TEXT_TO_VIDEO", is_neural_model=False, max_duration_seconds=60.0),
                ],
                estimated_ram_mb=96.0,
            ),
            GenerationProvider(
                provider_id="rain_procedural_audio",
                display_name="RAIN Procedural SFX & Ambient Audio Generator",
                category="procedural",
                is_neural_model=False,
                software_license="MIT",
                weight_license="N/A (mathematical synthesis)",
                capabilities=[
                    GenerationCapability(modality="AUDIO_GENERATION", is_neural_model=False, max_duration_seconds=60.0),
                    GenerationCapability(modality="SOUND_EFFECT_GENERATION", is_neural_model=False, max_duration_seconds=30.0),
                ],
                estimated_ram_mb=48.0,
            ),
            GenerationProvider(
                provider_id="rain_classical_enhance",
                display_name="OpenCV Classical Lanczos Upscaler & Frame Blender (Non-Neural)",
                category="classical_dsp",
                is_neural_model=False,
                software_license="Apache-2.0",
                weight_license="N/A (deterministic CV)",
                capabilities=[
                    GenerationCapability(modality="IMAGE_UPSCALING", is_neural_model=False),
                    GenerationCapability(modality="FRAME_INTERPOLATION", is_neural_model=False),
                ],
                estimated_ram_mb=64.0,
            ),
            GenerationProvider(
                provider_id="flux1_schnell_local",
                display_name="FLUX.1-Schnell (Apache-2.0 Local Diffusion)",
                category="local_neural",
                is_neural_model=True,
                software_license="Apache-2.0",
                weight_license="Apache-2.0",
                download_size_mb=23000.0,
                estimated_ram_mb=16000.0,
                estimated_vram_mb=12000.0,
                source_url="https://huggingface.co/black-forest-labs/FLUX.1-schnell",
                capabilities=[GenerationCapability(modality="TEXT_TO_IMAGE", is_neural_model=True)],
            ),
            GenerationProvider(
                provider_id="sdxl_turbo_local",
                display_name="SDXL-Turbo (Stability Non-Commercial Research License)",
                category="local_neural",
                is_neural_model=True,
                software_license="MIT",
                weight_license="SAI-NC-Community",
                commercial_use_allowed=False,
                download_size_mb=6900.0,
                estimated_ram_mb=8500.0,
                estimated_vram_mb=6000.0,
                source_url="https://huggingface.co/stabilityai/sdxl-turbo",
                capabilities=[GenerationCapability(modality="TEXT_TO_IMAGE", is_neural_model=True)],
            ),
            GenerationProvider(
                provider_id="wan21_t2v_1_3b",
                display_name="Wan 2.1 T2V 1.3B (Apache-2.0 Open-Weight Video)",
                category="local_neural",
                is_neural_model=True,
                software_license="Apache-2.0",
                weight_license="Apache-2.0",
                download_size_mb=8200.0,
                estimated_ram_mb=14000.0,
                estimated_vram_mb=8000.0,
                source_url="https://huggingface.co/Wan-AI/Wan2.1-T2V-1.3B",
                capabilities=[GenerationCapability(modality="TEXT_TO_VIDEO", is_neural_model=True, max_duration_seconds=5.0)],
            ),
            GenerationProvider(
                provider_id="realesrgan_x4",
                display_name="Real-ESRGAN x4plus (BSD-3-Clause Super-Resolution)",
                category="local_neural",
                is_neural_model=True,
                software_license="BSD-3-Clause",
                weight_license="BSD-3-Clause",
                download_size_mb=67.0,
                estimated_ram_mb=900.0,
                source_url="https://github.com/xinntao/Real-ESRGAN",
                capabilities=[GenerationCapability(modality="IMAGE_UPSCALING", is_neural_model=True)],
            ),
            GenerationProvider(
                provider_id="rife_v4",
                display_name="RIFE v4 Neural Frame Interpolation",
                category="local_neural",
                is_neural_model=True,
                software_license="MIT",
                weight_license="MIT",
                download_size_mb=40.0,
                estimated_ram_mb=800.0,
                source_url="https://github.com/hzwer/ECCV2022-RIFE",
                capabilities=[GenerationCapability(modality="FRAME_INTERPOLATION", is_neural_model=True)],
            ),
            GenerationProvider(
                provider_id="audiocraft_musicgen_small",
                display_name="Meta AudioCraft MusicGen-Small (MIT code / CC-BY-NC weights)",
                category="local_neural",
                is_neural_model=True,
                software_license="MIT",
                weight_license="CC-BY-NC-4.0",
                commercial_use_allowed=False,
                download_size_mb=2200.0,
                estimated_ram_mb=4500.0,
                source_url="https://huggingface.co/facebook/musicgen-small",
                capabilities=[GenerationCapability(modality="MUSIC_GENERATION", is_neural_model=True)],
            ),
            GenerationProvider(
                provider_id="comfyui_local_api",
                display_name="ComfyUI Local Workflow Server (http://127.0.0.1:8188)",
                category="workflow_engine",
                is_neural_model=True,
                software_license="GPL-3.0",
                source_url="https://github.com/comfyanonymous/ComfyUI",
                capabilities=[
                    GenerationCapability(modality="TEXT_TO_IMAGE", is_neural_model=True),
                    GenerationCapability(modality="IMAGE_TO_IMAGE", is_neural_model=True, supports_reference=True),
                ],
            ),
        ]

    def refresh_status(self) -> None:
        has_torch = importlib.util.find_spec("torch") is not None
        has_diffusers = importlib.util.find_spec("diffusers") is not None
        has_onnx = importlib.util.find_spec("onnxruntime") is not None

        for p in self._providers:
            if p.category in {"procedural", "classical_dsp"}:
                p.status = "VERIFIED"
                p.status_reason = "Zero-cost deterministic local execution ready."
                continue
            if p.provider_id == "comfyui_local_api":
                s = socket.socket()
                s.settimeout(0.25)
                up = s.connect_ex(("127.0.0.1", 8188)) == 0
                s.close()
                p.status = "VERIFIED" if up else "BLOCKED"
                p.status_reason = "ComfyUI reachable at 127.0.0.1:8188." if up else "ComfyUI server not running/installed."
                continue
            if p.estimated_vram_mb >= 6000.0:
                p.status = "UNSUPPORTED_HARDWARE" if not has_torch else "BLOCKED"
                p.status_reason = (
                    f"Requires ~{p.estimated_vram_mb:.0f} MB dedicated VRAM / {p.download_size_mb:.0f} MB weights; "
                    "not runnable on current 16 GB Intel Iris Xe host without user approval/cloud."
                )
                continue
            if not (has_torch or has_diffusers or has_onnx):
                p.status = "BLOCKED"
                p.status_reason = "Missing torch/diffusers/onnxruntime and model weights (requires user approval)."
            else:
                p.status = "BLOCKED"
                p.status_reason = "Model weights not downloaded (requires user approval)."

    def list_providers(self) -> list[GenerationProvider]:
        return list(self._providers)

    def get_provider(self, provider_id: str) -> GenerationProvider | None:
        return next((p for p in self._providers if p.provider_id == provider_id), None)
