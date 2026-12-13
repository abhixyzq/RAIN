"""Unit tests for hardware detection, dependency checks, capability registry, and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from rain.cli.main import main
from rain.core.config import ExecutionProfile, RainSettings
from rain.system.capabilities import CapabilityStatus, classify_execution_profile, evaluate_capabilities
from rain.system.dependencies import inspect_dependencies
from rain.system.hardware import (
    CpuInfo,
    DiskInfo,
    FfmpegInfo,
    GpuInfo,
    HardwareSnapshot,
    MemoryInfo,
    detect_hardware,
)


def _make_snapshot(gpus: list[GpuInfo], total_ram_gb: float = 16.0) -> HardwareSnapshot:
    return HardwareSnapshot(
        os_name="Windows",
        os_version="10.0.26300",
        os_release="11",
        python_version="3.11.9",
        python_executable="python",
        in_virtualenv=True,
        cpu=CpuInfo(model="Test CPU", architecture="AMD64", logical_cores=8),
        memory=MemoryInfo(total_gb=total_ram_gb, available_gb=8.0, used_percent=50.0),
        gpus=gpus,
        disk=DiskInfo(path=".", total_gb=500.0, free_gb=100.0, used_gb=400.0),
        ffmpeg=FfmpegInfo(available=True, ffprobe_available=True, hwaccels=["qsv"]),
    )


def test_profile_classification_matrix() -> None:
    assert classify_execution_profile(_make_snapshot([])) == ExecutionProfile.CPU_ONLY
    assert (
        classify_execution_profile(
            _make_snapshot([GpuInfo(name="Intel Iris Xe", vendor="intel", is_integrated=True)])
        )
        == ExecutionProfile.INTEGRATED_GPU
    )
    assert (
        classify_execution_profile(
            _make_snapshot([GpuInfo(name="RTX 4060", vendor="nvidia", vram_gb=8.0, is_integrated=False)])
        )
        == ExecutionProfile.DEDICATED_GPU
    )
    assert (
        classify_execution_profile(
            _make_snapshot(
                [GpuInfo(name="RTX 4090", vendor="nvidia", vram_gb=24.0, is_integrated=False)],
                total_ram_gb=64.0,
            )
        )
        == ExecutionProfile.WORKSTATION
    )


def test_detect_hardware_and_dependencies_on_host(tmp_path: Path) -> None:
    hw = detect_hardware(tmp_path)
    assert hw.cpu.logical_cores >= 1
    assert hw.memory.total_gb > 0
    assert hw.disk.total_gb > 0

    deps = inspect_dependencies()
    dep_names = {d.name for d in deps.items}
    assert {"pydantic", "pytest", "ffmpeg", "ffprobe", "git"}.issubset(dep_names)

    settings = RainSettings(workspace_root=tmp_path)
    report = evaluate_capabilities(settings, hw, deps)
    cap_map = {c.id: c for c in report.capabilities}
    assert cap_map["core.config_and_logging"].status == CapabilityStatus.AVAILABLE
    assert cap_map["core.system_intelligence"].status == CapabilityStatus.AVAILABLE


def test_cli_doctor_json_and_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["version"]) == 0
    assert "RAIN v" in capsys.readouterr().out

    assert main(["doctor", "--json", "--no-log-file"]) == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert "hardware" in payload
    assert "dependencies" in payload
    assert "capabilities" in payload
