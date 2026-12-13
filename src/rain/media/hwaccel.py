"""Hardware acceleration probing, actual encoder smoke-testing, and fallback selection."""

from __future__ import annotations

import time
from typing import Literal

from pydantic import BaseModel, Field

from rain.core.logging import get_logger
from rain.media.ffmpeg import FfmpegExecutionError, FfmpegRunner
from rain.system.hardware import HardwareSnapshot, detect_hardware

logger = get_logger("media.hwaccel")


class EncoderTestResult(BaseModel):
    """Result of an actual encode smoke test for a video encoder."""

    encoder: str
    codec: Literal["h264", "hevc", "av1"]
    backend: Literal["qsv", "nvenc", "amf", "software"]
    is_hardware: bool
    passed: bool
    elapsed_seconds: float = 0.0
    error: str = ""


class EncoderSelection(BaseModel):
    """Selected encoder configuration with fallback reason."""

    encoder: str
    codec: Literal["h264", "hevc", "av1"]
    backend: Literal["qsv", "nvenc", "amf", "software"]
    is_hardware: bool
    fallback_used: bool = False
    reason: str


class HardwareAccelerationReport(BaseModel):
    """Verified hardware acceleration and encoder test report."""

    available_hwaccels: list[str] = Field(default_factory=list)
    tested_encoders: list[EncoderTestResult] = Field(default_factory=list)
    preferred_h264: EncoderSelection
    preferred_hevc: EncoderSelection


def smoke_test_encoder(
    runner: FfmpegRunner,
    encoder: str,
    codec: Literal["h264", "hevc", "av1"],
    backend: Literal["qsv", "nvenc", "amf", "software"],
    is_hardware: bool,
) -> EncoderTestResult:
    """Run a real 0.2s synthetic encode to verify the encoder actually works on this host."""
    start = time.monotonic()
    args = [
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=320x180:rate=30:duration=0.2",
        "-c:v",
        encoder,
        "-f",
        "null",
        "-",
    ]
    try:
        runner.run_ffmpeg(args, timeout=15.0, validate_output=False)
        return EncoderTestResult(
            encoder=encoder,
            codec=codec,
            backend=backend,
            is_hardware=is_hardware,
            passed=True,
            elapsed_seconds=round(time.monotonic() - start, 3),
        )
    except FfmpegExecutionError as exc:
        return EncoderTestResult(
            encoder=encoder,
            codec=codec,
            backend=backend,
            is_hardware=is_hardware,
            passed=False,
            elapsed_seconds=round(time.monotonic() - start, 3),
            error=exc.result.error_message[:200],
        )


def test_hardware_acceleration(
    runner: FfmpegRunner | None = None,
    hardware: HardwareSnapshot | None = None,
) -> HardwareAccelerationReport:
    """Test relevant hardware and software encoders and select verified paths."""
    ff = runner or FfmpegRunner()
    hw = hardware or detect_hardware()

    candidates: list[tuple[str, Literal["h264", "hevc", "av1"], Literal["qsv", "nvenc", "amf", "software"], bool]] = [
        ("h264_qsv", "h264", "qsv", True),
        ("hevc_qsv", "hevc", "qsv", True),
        ("h264_nvenc", "h264", "nvenc", True),
        ("libx264", "h264", "software", False),
        ("libx265", "hevc", "software", False),
    ]

    listed = set(hw.ffmpeg.key_encoders)
    results: list[EncoderTestResult] = []
    for enc, codec, backend, is_hw in candidates:
        if listed and enc not in listed:
            results.append(
                EncoderTestResult(
                    encoder=enc,
                    codec=codec,
                    backend=backend,
                    is_hardware=is_hw,
                    passed=False,
                    error="Not listed by ffmpeg -encoders",
                )
            )
            continue
        results.append(smoke_test_encoder(ff, enc, codec, backend, is_hw))

    def _pick(codec: Literal["h264", "hevc"], prefer_hardware: bool = True) -> EncoderSelection:
        passing = [r for r in results if r.codec == codec and r.passed]
        hw_passing = [r for r in passing if r.is_hardware]
        sw_passing = [r for r in passing if not r.is_hardware]

        if prefer_hardware and hw_passing:
            chosen = hw_passing[0]
            return EncoderSelection(
                encoder=chosen.encoder,
                codec=codec,
                backend=chosen.backend,
                is_hardware=True,
                fallback_used=False,
                reason=f"Verified hardware encoder '{chosen.encoder}' passed smoke test.",
            )
        if sw_passing:
            chosen = sw_passing[0]
            return EncoderSelection(
                encoder=chosen.encoder,
                codec=codec,
                backend=chosen.backend,
                is_hardware=False,
                fallback_used=prefer_hardware,
                reason=f"Selected software fallback '{chosen.encoder}' (hardware unavailable or failed).",
            )
        return EncoderSelection(
            encoder="libx264" if codec == "h264" else "libx265",
            codec=codec,
            backend="software",
            is_hardware=False,
            fallback_used=True,
            reason="No encoder passed smoke test; defaulting to software.",
        )

    return HardwareAccelerationReport(
        available_hwaccels=hw.ffmpeg.hwaccels,
        tested_encoders=results,
        preferred_h264=_pick("h264", prefer_hardware=True),
        preferred_hevc=_pick("hevc", prefer_hardware=True),
    )
