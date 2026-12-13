"""Dependency availability checks for external binaries and Python packages."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import shutil
import subprocess
from typing import Literal

from pydantic import BaseModel, Field


class DependencyStatus(BaseModel):
    """Availability status of a single binary or Python package."""

    name: str
    kind: Literal["binary", "python_package"]
    tier: Literal["core_phase_01", "media_engine", "ai_runtime", "optional_nle", "future_ui"]
    available: bool
    version: str | None = None
    location: str | None = None
    license: str
    notes: str = ""


class DependencyReport(BaseModel):
    """Aggregated dependency inspection report."""

    items: list[DependencyStatus] = Field(default_factory=list)

    @property
    def available_count(self) -> int:
        return sum(1 for item in self.items if item.available)

    @property
    def missing_count(self) -> int:
        return sum(1 for item in self.items if not item.available)


def _probe_binary(
    name: str,
    tier: Literal["core_phase_01", "media_engine", "ai_runtime", "optional_nle", "future_ui"],
    license_name: str,
    version_args: list[str] | None = None,
    notes: str = "",
) -> DependencyStatus:
    path = shutil.which(name)
    if not path:
        return DependencyStatus(
            name=name,
            kind="binary",
            tier=tier,
            available=False,
            license=license_name,
            notes=notes,
        )

    version: str | None = None
    if version_args:
        try:
            res = subprocess.run(
                [path, *version_args],
                capture_output=True,
                text=True,
                timeout=3.0,
                shell=False,
                check=False,
            )
            text = (res.stdout or res.stderr or "").strip()
            if text:
                version = text.splitlines()[0][:120]
        except (OSError, subprocess.SubprocessError):
            pass

    return DependencyStatus(
        name=name,
        kind="binary",
        tier=tier,
        available=True,
        version=version,
        location=path,
        license=license_name,
        notes=notes,
    )


def _probe_python_package(
    package_name: str,
    import_name: str,
    tier: Literal["core_phase_01", "media_engine", "ai_runtime", "optional_nle", "future_ui"],
    license_name: str,
    notes: str = "",
) -> DependencyStatus:
    spec = importlib.util.find_spec(import_name)
    if spec is None:
        return DependencyStatus(
            name=package_name,
            kind="python_package",
            tier=tier,
            available=False,
            license=license_name,
            notes=notes,
        )

    version: str | None = None
    try:
        version = importlib.metadata.version(package_name)
    except importlib.metadata.PackageNotFoundError:
        pass

    return DependencyStatus(
        name=package_name,
        kind="python_package",
        tier=tier,
        available=True,
        version=version,
        location=spec.origin,
        license=license_name,
        notes=notes,
    )


def inspect_dependencies() -> DependencyReport:
    """Probe local binaries and Python packages without downloading or installing anything."""
    items = [
        # Core Phase 01
        _probe_python_package("pydantic", "pydantic", "core_phase_01", "MIT", "Validated schemas & settings"),
        _probe_python_package("pytest", "pytest", "core_phase_01", "MIT", "Automated test runner"),
        _probe_binary("git", "core_phase_01", "GPL-2.0", ["--version"], "Version control"),
        # Media Engine
        _probe_binary("ffmpeg", "media_engine", "GPL-3.0", ["-version"], "Core media transcode & filter engine"),
        _probe_binary("ffprobe", "media_engine", "GPL-3.0", ["-version"], "Media stream metadata inspection"),
        _probe_python_package("opentimelineio", "opentimelineio", "media_engine", "Apache-2.0", "Canonical NLE timeline (Phase 02)"),
        _probe_python_package("scenedetect", "scenedetect", "media_engine", "BSD-3-Clause", "Scene cut detection (Phase 03)"),
        _probe_python_package("opencv-python", "cv2", "media_engine", "Apache-2.0", "Frame analysis (Phase 03)"),
        # AI Runtime
        _probe_binary("ollama", "ai_runtime", "MIT", ["--version"], "Local LLM runner (Phase 05)"),
        _probe_python_package("onnxruntime", "onnxruntime", "ai_runtime", "MIT", "Cross-platform ONNX inference (Phase 03)"),
        _probe_python_package("openvino", "openvino", "ai_runtime", "Apache-2.0", "Intel Iris Xe / CPU inference (Phase 03)"),
        _probe_python_package("torch", "torch", "ai_runtime", "BSD-3-Clause", "PyTorch runtime (optional for heavy models)"),
        _probe_python_package("faster-whisper", "faster_whisper", "ai_runtime", "MIT", "Local speech transcription (Phase 04)"),
        _probe_python_package("langgraph", "langgraph", "ai_runtime", "MIT", "Bounded agent orchestration (Phase 05)"),
        # Optional NLE & 3D
        _probe_binary("kdenlive", "optional_nle", "GPL-3.0", ["--version"], "Optional open-source NLE"),
        _probe_binary("melt", "optional_nle", "LGPL-2.1", ["--version"], "MLT CLI renderer"),
        _probe_binary("blender", "optional_nle", "GPL-3.0", ["--version"], "Optional 3D & VFX engine"),
        # Future UI / Infrastructure
        _probe_binary("node", "future_ui", "MIT", ["--version"], "RAIN Studio frontend / Motion Canvas"),
        _probe_binary("docker", "future_ui", "Apache-2.0", ["--version"], "Optional containerization"),
        _probe_python_package("fastapi", "fastapi", "future_ui", "MIT", "Local API backend (Phase 06)"),
    ]
    return DependencyReport(items=items)
