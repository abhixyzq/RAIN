"""Cross-platform hardware, Python environment, and FFmpeg detection."""

from __future__ import annotations

import ctypes
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class CpuInfo(BaseModel):
    """Detected CPU information."""

    model: str
    architecture: str
    logical_cores: int = Field(ge=1)


class MemoryInfo(BaseModel):
    """Detected physical system memory."""

    total_gb: float = Field(ge=0.0)
    available_gb: float = Field(ge=0.0)
    used_percent: float = Field(ge=0.0, le=100.0)


class GpuInfo(BaseModel):
    """Detected GPU adapter."""

    name: str
    vendor: Literal["nvidia", "amd", "intel", "apple", "unknown"] = "unknown"
    vram_gb: float | None = Field(default=None, ge=0.0)
    is_integrated: bool = False
    driver_version: str | None = None


class DiskInfo(BaseModel):
    """Disk usage for the target workspace path."""

    path: str
    total_gb: float = Field(ge=0.0)
    free_gb: float = Field(ge=0.0)
    used_gb: float = Field(ge=0.0)


class FfmpegInfo(BaseModel):
    """FFmpeg and FFprobe availability and capabilities."""

    available: bool = False
    ffmpeg_path: str | None = None
    ffprobe_available: bool = False
    ffprobe_path: str | None = None
    version: str | None = None
    hwaccels: list[str] = Field(default_factory=list)
    key_encoders: list[str] = Field(default_factory=list)
    key_filters: list[str] = Field(default_factory=list)


class HardwareSnapshot(BaseModel):
    """Complete host hardware and runtime environment snapshot."""

    os_name: str
    os_version: str
    os_release: str
    python_version: str
    python_executable: str
    in_virtualenv: bool
    cpu: CpuInfo
    memory: MemoryInfo
    gpus: list[GpuInfo] = Field(default_factory=list)
    disk: DiskInfo
    ffmpeg: FfmpegInfo


def _run_safe_command(args: list[str], timeout: float = 5.0) -> str | None:
    """Execute a fixed argument list without shell expansion."""
    try:
        completed = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            shell=False,
            check=False,
        )
        output = (completed.stdout or "") + ("\n" + completed.stderr if completed.stderr else "")
        return output.strip() if output.strip() else None
    except (OSError, subprocess.SubprocessError):
        return None


def _classify_gpu_vendor(text: str) -> Literal["nvidia", "amd", "intel", "apple", "unknown"]:
    lowered = text.lower()
    if "nvidia" in lowered or "geforce" in lowered or "quadro" in lowered or "rtx" in lowered:
        return "nvidia"
    if "intel" in lowered or "iris" in lowered or "uhd" in lowered or "arc" in lowered:
        return "intel"
    if "amd" in lowered or "radeon" in lowered:
        return "amd"
    if "apple" in lowered:
        return "apple"
    return "unknown"


def _detect_cpu() -> CpuInfo:
    arch = platform.machine() or "unknown"
    cores = os.cpu_count() or 1
    model = platform.processor() or "Unknown CPU"

    if platform.system() == "Windows":
        try:
            import winreg

            key_path = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
                reg_name = winreg.QueryValueEx(key, "ProcessorNameString")[0]
                if isinstance(reg_name, str) and reg_name.strip():
                    model = reg_name.strip()
        except OSError:
            pass
    elif platform.system() == "Linux":
        cpuinfo = Path("/proc/cpuinfo")
        if cpuinfo.is_file():
            for line in cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.lower().startswith("model name"):
                    _, _, val = line.partition(":")
                    if val.strip():
                        model = val.strip()
                        break

    return CpuInfo(model=model, architecture=arch, logical_cores=cores)


def _detect_memory() -> MemoryInfo:
    if platform.system() == "Windows":
        class _MemoryStatusEx(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = _MemoryStatusEx(dwLength=ctypes.sizeof(_MemoryStatusEx))
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            total_gb = round(status.ullTotalPhys / (1024**3), 2)
            avail_gb = round(status.ullAvailPhys / (1024**3), 2)
            return MemoryInfo(
                total_gb=total_gb,
                available_gb=avail_gb,
                used_percent=float(status.dwMemoryLoad),
            )
    elif platform.system() == "Linux":
        meminfo = Path("/proc/meminfo")
        if meminfo.is_file():
            values: dict[str, int] = {}
            for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    values[parts[0].rstrip(":")] = int(parts[1])
            total_kb = values.get("MemTotal", 0)
            avail_kb = values.get("MemAvailable", values.get("MemFree", 0))
            if total_kb > 0:
                total_gb = round(total_kb / (1024**2), 2)
                avail_gb = round(avail_kb / (1024**2), 2)
                used_pct = round(((total_kb - avail_kb) / total_kb) * 100.0, 1)
                return MemoryInfo(total_gb=total_gb, available_gb=avail_gb, used_percent=used_pct)

    return MemoryInfo(total_gb=0.0, available_gb=0.0, used_percent=0.0)


def _detect_gpus() -> list[GpuInfo]:
    gpus: list[GpuInfo] = []
    seen_names: set[str] = set()

    nvidia_smi = shutil.which("nvidia-smi")
    if nvidia_smi:
        out = _run_safe_command(
            [nvidia_smi, "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"]
        )
        if out:
            for line in out.splitlines():
                parts = [p.strip() for p in line.split(",")]
                if len(parts) >= 2:
                    name = parts[0]
                    vram_gb = round(float(parts[1]) / 1024.0, 2) if parts[1].replace(".", "", 1).isdigit() else None
                    driver = parts[2] if len(parts) >= 3 else None
                    gpus.append(
                        GpuInfo(
                            name=name,
                            vendor="nvidia",
                            vram_gb=vram_gb,
                            is_integrated=False,
                            driver_version=driver,
                        )
                    )
                    seen_names.add(name.lower())

    if platform.system() == "Windows":
        try:
            import winreg

            base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root_key:
                for idx in range(16):
                    try:
                        subkey_name = winreg.EnumKey(root_key, idx)
                    except OSError:
                        break
                    if not subkey_name.isdigit():
                        continue
                    with winreg.OpenKey(root_key, subkey_name) as subkey:
                        try:
                            desc = str(winreg.QueryValueEx(subkey, "DriverDesc")[0]).strip()
                        except OSError:
                            continue
                        if not desc or desc.lower() in seen_names:
                            continue
                        try:
                            provider = str(winreg.QueryValueEx(subkey, "ProviderName")[0]).strip()
                        except OSError:
                            provider = ""
                        try:
                            driver = str(winreg.QueryValueEx(subkey, "DriverVersion")[0]).strip()
                        except OSError:
                            driver = None
                        vram_gb: float | None = None
                        try:
                            raw_mem = winreg.QueryValueEx(subkey, "HardwareInformation.qwMemorySize")[0]
                            if isinstance(raw_mem, bytes):
                                raw_mem = int.from_bytes(raw_mem, "little")
                            if isinstance(raw_mem, int) and raw_mem > 0:
                                vram_gb = round(raw_mem / (1024**3), 2)
                        except OSError:
                            pass

                        vendor = _classify_gpu_vendor(f"{desc} {provider}")
                        is_integrated = vendor == "intel" and "arc" not in desc.lower()
                        if vendor == "amd" and "graphics" in desc.lower() and (vram_gb is None or vram_gb <= 2.0):
                            is_integrated = True
                        gpus.append(
                            GpuInfo(
                                name=desc,
                                vendor=vendor,
                                vram_gb=vram_gb,
                                is_integrated=is_integrated,
                                driver_version=driver,
                            )
                        )
                        seen_names.add(desc.lower())
        except OSError:
            pass

    return gpus


def _detect_ffmpeg() -> FfmpegInfo:
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    if not ffmpeg_path:
        return FfmpegInfo(
            available=False,
            ffprobe_available=bool(ffprobe_path),
            ffprobe_path=ffprobe_path,
        )

    version_out = _run_safe_command([ffmpeg_path, "-version"])
    version: str | None = None
    if version_out:
        first_line = version_out.splitlines()[0]
        match = re.search(r"ffmpeg version\s+(\S+)", first_line)
        version = match.group(1) if match else first_line

    hwaccels_out = _run_safe_command([ffmpeg_path, "-hide_banner", "-hwaccels"])
    hwaccels: list[str] = []
    if hwaccels_out:
        capture = False
        for line in hwaccels_out.splitlines():
            stripped = line.strip()
            if stripped.lower().startswith("hardware acceleration methods"):
                capture = True
                continue
            if capture and stripped:
                if " " in stripped or stripped.startswith(("ffmpeg", "built with", "configuration:", "lib")):
                    break
                hwaccels.append(stripped)

    encoders_out = _run_safe_command([ffmpeg_path, "-encoders"])
    candidate_encoders = [
        "libx264",
        "libx265",
        "libsvtav1",
        "h264_qsv",
        "hevc_qsv",
        "av1_qsv",
        "h264_nvenc",
        "hevc_nvenc",
        "h264_amf",
        "aac",
        "libopus",
    ]
    key_encoders = [
        enc for enc in candidate_encoders if encoders_out and re.search(rf"\b{re.escape(enc)}\b", encoders_out)
    ]

    filters_out = _run_safe_command([ffmpeg_path, "-filters"])
    candidate_filters = ["loudnorm", "vidstabdetect", "libvmaf", "whisper", "subtitles", "scale_qsv"]
    key_filters = [
        flt for flt in candidate_filters if filters_out and re.search(rf"\b{re.escape(flt)}\b", filters_out)
    ]

    return FfmpegInfo(
        available=True,
        ffmpeg_path=ffmpeg_path,
        ffprobe_available=bool(ffprobe_path),
        ffprobe_path=ffprobe_path,
        version=version,
        hwaccels=hwaccels,
        key_encoders=key_encoders,
        key_filters=key_filters,
    )


def detect_hardware(workspace_root: Path | None = None) -> HardwareSnapshot:
    """Collect a comprehensive, safe snapshot of host hardware and media tools."""
    target_path = (workspace_root or Path.cwd()).resolve()
    usage = shutil.disk_usage(target_path)
    disk = DiskInfo(
        path=str(target_path),
        total_gb=round(usage.total / (1024**3), 2),
        free_gb=round(usage.free / (1024**3), 2),
        used_gb=round(usage.used / (1024**3), 2),
    )

    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    os_name = platform.system()
    os_version = platform.version()
    os_release = platform.release()
    if os_name == "Windows" and os_release == "10":
        parts = os_version.split(".")
        if len(parts) >= 3 and parts[2].isdigit() and int(parts[2]) >= 22000:
            os_release = "11"

    return HardwareSnapshot(
        os_name=os_name,
        os_version=os_version,
        os_release=os_release,
        python_version=platform.python_version(),
        python_executable=sys.executable,
        in_virtualenv=in_venv,
        cpu=_detect_cpu(),
        memory=_detect_memory(),
        gpus=_detect_gpus(),
        disk=disk,
        ffmpeg=_detect_ffmpeg(),
    )
