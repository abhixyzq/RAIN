"""Capability registry and hardware-aware execution profile classifier."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field

from rain.core.config import ExecutionProfile, RainSettings
from rain.system.dependencies import DependencyReport
from rain.system.hardware import HardwareSnapshot


class CapabilityStatus(str, Enum):
    """Operational readiness of a RAIN capability on the current host."""

    AVAILABLE = "available"
    CONSTRAINED = "constrained"
    MISSING_DEPENDENCY = "missing_dependency"
    UNSUPPORTED_HARDWARE = "unsupported_hardware"
    NOT_IMPLEMENTED = "not_implemented"


class FeatureCapability(BaseModel):
    """Single capability entry in the RAIN registry."""

    id: str
    phase: str
    description: str
    status: CapabilityStatus
    reason: str
    recommended_action: str = ""


class CapabilityReport(BaseModel):
    """Full capability evaluation for the host and configuration."""

    selected_profile: ExecutionProfile
    detected_profile: ExecutionProfile
    capabilities: list[FeatureCapability] = Field(default_factory=list)


def classify_execution_profile(hardware: HardwareSnapshot) -> ExecutionProfile:
    """Determine the optimal execution profile from detected hardware."""
    discrete_gpus = [g for g in hardware.gpus if not g.is_integrated]
    integrated_gpus = [g for g in hardware.gpus if g.is_integrated]

    max_vram = max((g.vram_gb or 0.0 for g in discrete_gpus), default=0.0)
    if discrete_gpus and max_vram >= 16.0 and hardware.memory.total_gb >= 31.0:
        return ExecutionProfile.WORKSTATION
    if discrete_gpus:
        return ExecutionProfile.DEDICATED_GPU
    if integrated_gpus:
        return ExecutionProfile.INTEGRATED_GPU
    return ExecutionProfile.CPU_ONLY


def evaluate_capabilities(
    settings: RainSettings,
    hardware: HardwareSnapshot,
    dependencies: DependencyReport,
) -> CapabilityReport:
    """Evaluate all Phase 01+ capabilities against actual host hardware & packages."""
    detected_profile = classify_execution_profile(hardware)
    selected_profile = (
        detected_profile
        if settings.execution_profile == ExecutionProfile.AUTO
        else settings.execution_profile
    )

    dep_map = {item.name: item for item in dependencies.items}
    has_nvidia = any(g.vendor == "nvidia" and not g.is_integrated for g in hardware.gpus)
    has_intel_igpu = any(g.vendor == "intel" and g.is_integrated for g in hardware.gpus)
    max_discrete_vram = max(
        (g.vram_gb or 0.0 for g in hardware.gpus if not g.is_integrated),
        default=0.0,
    )

    caps: list[FeatureCapability] = [
        FeatureCapability(
            id="core.config_and_logging",
            phase="Phase 01",
            description="Validated Pydantic configuration, path-traversal guards, and structured logging",
            status=CapabilityStatus.AVAILABLE,
            reason="Active in Phase 01 runtime.",
        ),
        FeatureCapability(
            id="core.system_intelligence",
            phase="Phase 01",
            description="OS, CPU, RAM, GPU, disk, FFmpeg, and dependency probing",
            status=CapabilityStatus.AVAILABLE,
            reason=f"Detected profile '{detected_profile.value}' on {hardware.os_name}.",
        ),
        FeatureCapability(
            id="media.ffmpeg_processing",
            phase="Phase 02",
            description="FFmpeg/FFprobe media inspection, proxy generation, and rendering",
            status=(
                CapabilityStatus.AVAILABLE
                if hardware.ffmpeg.available and hardware.ffmpeg.ffprobe_available
                else CapabilityStatus.MISSING_DEPENDENCY
            ),
            reason=(
                f"FFmpeg {hardware.ffmpeg.version or 'detected'} with {len(hardware.ffmpeg.hwaccels)} hwaccels."
                if hardware.ffmpeg.available
                else "FFmpeg or FFprobe binary not found on PATH."
            ),
            recommended_action="" if hardware.ffmpeg.available else "Install FFmpeg and FFprobe.",
        ),
        FeatureCapability(
            id="media.hw_accel_qsv",
            phase="Phase 02",
            description="Intel Quick Sync Video (QSV) hardware transcoding",
            status=(
                CapabilityStatus.AVAILABLE
                if has_intel_igpu and "qsv" in hardware.ffmpeg.hwaccels
                else CapabilityStatus.UNSUPPORTED_HARDWARE
            ),
            reason=(
                "Intel Iris/UHD iGPU and FFmpeg QSV backend detected."
                if has_intel_igpu and "qsv" in hardware.ffmpeg.hwaccels
                else "Requires Intel GPU with QSV support in FFmpeg."
            ),
        ),
        FeatureCapability(
            id="media.hw_accel_nvenc",
            phase="Phase 02",
            description="NVIDIA NVENC/CUDA hardware video encoding",
            status=(
                CapabilityStatus.AVAILABLE
                if has_nvidia and "cuda" in hardware.ffmpeg.hwaccels
                else CapabilityStatus.UNSUPPORTED_HARDWARE
            ),
            reason=(
                "NVIDIA GPU and CUDA FFmpeg support detected."
                if has_nvidia
                else "No NVIDIA GPU detected on host; use QSV or CPU libx264/libsvtav1 instead."
            ),
        ),
        FeatureCapability(
            id="timeline.opentimelineio",
            phase="Phase 02",
            description="Canonical OpenTimelineIO timeline interchange",
            status=(
                CapabilityStatus.AVAILABLE
                if dep_map["opentimelineio"].available
                else CapabilityStatus.MISSING_DEPENDENCY
            ),
            reason=(
                "OpenTimelineIO installed and integrated with canonical timeline adapter."
                if dep_map["opentimelineio"].available
                else "opentimelineio not yet installed."
            ),
            recommended_action="" if dep_map["opentimelineio"].available else "pip install opentimelineio",
        ),
        FeatureCapability(
            id="ai.igpu_openvino_inference",
            phase="Phase 03",
            description="Local vision/audio inference via OpenVINO + ONNX Runtime on Intel iGPU/CPU",
            status=(
                CapabilityStatus.MISSING_DEPENDENCY
                if not (dep_map["openvino"].available and dep_map["onnxruntime"].available)
                else CapabilityStatus.NOT_IMPLEMENTED
            ),
            reason=(
                "Host supports Intel OpenVINO, but openvino/onnxruntime packages are not installed yet."
                if not (dep_map["openvino"].available and dep_map["onnxruntime"].available)
                else "Packages installed; vision pipeline scheduled for Phase 03."
            ),
            recommended_action="pip install onnxruntime openvino (in Phase 03).",
        ),
        FeatureCapability(
            id="ai.local_llm_orchestration",
            phase="Phase 05",
            description="Local quantized LLM creative planning via Ollama / llama.cpp",
            status=(
                CapabilityStatus.CONSTRAINED
                if hardware.memory.total_gb <= 16.5 and not has_nvidia
                else CapabilityStatus.MISSING_DEPENDENCY
            ),
            reason=(
                f"Host has {hardware.memory.total_gb} GB shared RAM without discrete VRAM; "
                "constrained to small quantized GGUF models (<=4B-7B Q4_K_M), and Ollama is not installed."
                if not dep_map["ollama"].available
                else "Ollama installed; agent orchestration scheduled for Phase 05."
            ),
            recommended_action="Install Ollama or llama-cpp-python with small Q4_K_M models in Phase 05.",
        ),
        FeatureCapability(
            id="gen.local_video_diffusion",
            phase="Future",
            description="Local heavy text-to-video / high-res diffusion (Wan, LTX-Video, FLUX.1)",
            status=(
                CapabilityStatus.UNSUPPORTED_HARDWARE
                if max_discrete_vram < 8.0
                else CapabilityStatus.NOT_IMPLEMENTED
            ),
            reason=(
                f"Requires discrete GPU with >= 8-12 GB VRAM; host has "
                f"{'integrated GPU only' if not has_nvidia else f'{max_discrete_vram} GB VRAM'}."
            ),
            recommended_action="Use user-provided raw footage, 2D motion graphics, or proxy workflows.",
        ),
    ]

    return CapabilityReport(
        selected_profile=selected_profile,
        detected_profile=detected_profile,
        capabilities=caps,
    )
