"""Secure, reusable FFmpeg and FFprobe execution engine."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
from enum import Enum
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, Field

from rain.core.logging import get_logger
from rain.core.security import SecurityViolationError, is_network_or_protocol_uri

logger = get_logger("media.ffmpeg")

_TIME_PATTERN = re.compile(r"out_time_us=(\d+)")
_SPEED_PATTERN = re.compile(r"speed=\s*([0-9.]+x|N/A)")


class FfmpegErrorCategory(str, Enum):
    """Classified FFmpeg/FFprobe failure categories."""

    NONE = "none"
    BINARY_MISSING = "binary_missing"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
    INVALID_INPUT = "invalid_input"
    ENCODER_UNAVAILABLE = "encoder_unavailable"
    PERMISSION_OR_IO = "permission_or_io"
    UNKNOWN = "unknown"


class FfmpegProgress(BaseModel):
    """Parsed progress update from FFmpeg `-progress pipe:1`."""

    out_time_seconds: float = 0.0
    speed: str | None = None
    percent: float | None = None


class FfmpegExecutionResult(BaseModel):
    """Structured result of an FFmpeg or FFprobe subprocess execution."""

    command: list[str]
    returncode: int
    success: bool
    duration_seconds: float
    stdout: str = ""
    stderr: str = ""
    output_path: str | None = None
    error_category: FfmpegErrorCategory = FfmpegErrorCategory.NONE
    error_message: str = ""


class FfmpegExecutionError(RuntimeError):
    """Raised when FFmpeg/FFprobe execution fails."""

    def __init__(self, result: FfmpegExecutionResult) -> None:
        self.result = result
        super().__init__(
            f"FFmpeg failed ({result.error_category.value}, exit={result.returncode}): {result.error_message}"
        )


def classify_ffmpeg_error(stderr: str, returncode: int) -> FfmpegErrorCategory:
    """Classify FFmpeg stderr into a structured error category."""
    if returncode == 0:
        return FfmpegErrorCategory.NONE
    lowered = stderr.lower()
    if any(tok in lowered for tok in ("no such file or directory", "invalid data found", "moov atom not found")):
        return FfmpegErrorCategory.INVALID_INPUT
    if any(
        tok in lowered
        for tok in (
            "unknown encoder",
            "cannot load",
            "no capable devices found",
            "error initializing output stream",
            "mfx",
            "qsv",
            "nvenc",
        )
    ):
        return FfmpegErrorCategory.ENCODER_UNAVAILABLE
    if any(tok in lowered for tok in ("permission denied", "i/o error", "no space left")):
        return FfmpegErrorCategory.PERMISSION_OR_IO
    return FfmpegErrorCategory.UNKNOWN


def _validate_command_args(args: list[str], allow_network: bool = False) -> None:
    """Validate FFmpeg/FFprobe argument list before subprocess invocation."""
    for arg in args:
        if "\x00" in arg or "\n" in arg or "\r" in arg:
            raise SecurityViolationError("Control characters are not allowed in FFmpeg arguments.")
        if not allow_network and is_network_or_protocol_uri(arg):
            raise SecurityViolationError(f"Network/protocol URI blocked by security policy: '{arg}'")


class FfmpegRunner:
    """Safe, structured runner for FFmpeg and FFprobe."""

    def __init__(
        self,
        ffmpeg_path: str | None = None,
        ffprobe_path: str | None = None,
        allow_network: bool = False,
    ) -> None:
        self.ffmpeg_path = ffmpeg_path or shutil.which("ffmpeg")
        self.ffprobe_path = ffprobe_path or shutil.which("ffprobe")
        self.allow_network = allow_network

    def run_ffprobe(self, media_path: Path, timeout: float = 30.0) -> dict[str, Any]:
        """Run FFprobe on a local media file and return parsed JSON metadata."""
        if not self.ffprobe_path:
            raise FfmpegExecutionError(
                FfmpegExecutionResult(
                    command=["ffprobe"],
                    returncode=-1,
                    success=False,
                    duration_seconds=0.0,
                    error_category=FfmpegErrorCategory.BINARY_MISSING,
                    error_message="ffprobe binary not found on PATH.",
                )
            )
        args = [
            self.ffprobe_path,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(media_path),
        ]
        _validate_command_args(args, allow_network=self.allow_network)
        start = time.monotonic()
        try:
            proc = subprocess.run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                shell=False,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise FfmpegExecutionError(
                FfmpegExecutionResult(
                    command=args,
                    returncode=-1,
                    success=False,
                    duration_seconds=round(time.monotonic() - start, 3),
                    error_category=FfmpegErrorCategory.TIMEOUT,
                    error_message=f"ffprobe timed out after {timeout}s",
                )
            ) from exc

        elapsed = round(time.monotonic() - start, 3)
        if proc.returncode != 0 or not proc.stdout.strip():
            result = FfmpegExecutionResult(
                command=args,
                returncode=proc.returncode,
                success=False,
                duration_seconds=elapsed,
                stdout=proc.stdout,
                stderr=proc.stderr,
                error_category=FfmpegErrorCategory.INVALID_INPUT,
                error_message=proc.stderr.strip() or "ffprobe returned empty output.",
            )
            raise FfmpegExecutionError(result)

        try:
            return json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            raise FfmpegExecutionError(
                FfmpegExecutionResult(
                    command=args,
                    returncode=proc.returncode,
                    success=False,
                    duration_seconds=elapsed,
                    stdout=proc.stdout,
                    stderr=proc.stderr,
                    error_category=FfmpegErrorCategory.INVALID_INPUT,
                    error_message=f"Invalid JSON from ffprobe: {exc}",
                )
            ) from exc

    def run_ffmpeg(
        self,
        args: list[str],
        *,
        output_path: Path | None = None,
        timeout: float = 300.0,
        expected_duration_seconds: float | None = None,
        on_progress: Callable[[FfmpegProgress], None] | None = None,
        cancel_event: threading.Event | None = None,
        validate_output: bool = True,
    ) -> FfmpegExecutionResult:
        """Execute FFmpeg with structured arguments, timeout, cancellation, and output checks."""
        if not self.ffmpeg_path:
            raise FfmpegExecutionError(
                FfmpegExecutionResult(
                    command=["ffmpeg", *args],
                    returncode=-1,
                    success=False,
                    duration_seconds=0.0,
                    error_category=FfmpegErrorCategory.BINARY_MISSING,
                    error_message="ffmpeg binary not found on PATH.",
                )
            )

        full_cmd = [self.ffmpeg_path, "-hide_banner", "-nostdin", *args]
        if on_progress is not None and "-progress" not in args:
            full_cmd.extend(["-progress", "pipe:1"])

        _validate_command_args(full_cmd, allow_network=self.allow_network)
        logger.debug("Executing FFmpeg: %s", " ".join(full_cmd))

        start = time.monotonic()
        proc = subprocess.Popen(
            full_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            shell=False,
        )

        stdout_lines: list[str] = []
        stderr_lines: list[str] = []

        def _read_stderr() -> None:
            assert proc.stderr is not None
            for line in proc.stderr:
                stderr_lines.append(line)

        stderr_thread = threading.Thread(target=_read_stderr, daemon=True)
        stderr_thread.start()

        cancelled = False
        timed_out = False
        assert proc.stdout is not None

        while proc.poll() is None:
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                proc.terminate()
                break
            if time.monotonic() - start > timeout:
                timed_out = True
                proc.terminate()
                break
            line = proc.stdout.readline()
            if line:
                stdout_lines.append(line)
                if on_progress is not None:
                    t_match = _TIME_PATTERN.search(line)
                    if t_match:
                        secs = int(t_match.group(1)) / 1_000_000.0
                        pct = (
                            min(100.0, round((secs / expected_duration_seconds) * 100.0, 1))
                            if expected_duration_seconds and expected_duration_seconds > 0
                            else None
                        )
                        on_progress(FfmpegProgress(out_time_seconds=secs, percent=pct))
            else:
                time.sleep(0.02)

        rem_out, _ = proc.communicate(timeout=5.0)
        if rem_out:
            stdout_lines.append(rem_out)
        stderr_thread.join(timeout=2.0)

        elapsed = round(time.monotonic() - start, 3)
        stdout_text = "".join(stdout_lines)
        stderr_text = "".join(stderr_lines)

        if cancelled:
            res = FfmpegExecutionResult(
                command=full_cmd,
                returncode=proc.returncode or -1,
                success=False,
                duration_seconds=elapsed,
                stdout=stdout_text,
                stderr=stderr_text,
                output_path=str(output_path) if output_path else None,
                error_category=FfmpegErrorCategory.CANCELLED,
                error_message="FFmpeg execution cancelled.",
            )
            raise FfmpegExecutionError(res)

        if timed_out:
            res = FfmpegExecutionResult(
                command=full_cmd,
                returncode=proc.returncode or -1,
                success=False,
                duration_seconds=elapsed,
                stdout=stdout_text,
                stderr=stderr_text,
                output_path=str(output_path) if output_path else None,
                error_category=FfmpegErrorCategory.TIMEOUT,
                error_message=f"FFmpeg execution timed out after {timeout}s.",
            )
            raise FfmpegExecutionError(res)

        if proc.returncode != 0:
            cat = classify_ffmpeg_error(stderr_text, proc.returncode)
            res = FfmpegExecutionResult(
                command=full_cmd,
                returncode=proc.returncode,
                success=False,
                duration_seconds=elapsed,
                stdout=stdout_text,
                stderr=stderr_text,
                output_path=str(output_path) if output_path else None,
                error_category=cat,
                error_message=stderr_text.strip()[-400:] if stderr_text.strip() else "FFmpeg exited with non-zero code.",
            )
            raise FfmpegExecutionError(res)

        if validate_output and output_path is not None:
            if not output_path.is_file() or output_path.stat().st_size == 0:
                res = FfmpegExecutionResult(
                    command=full_cmd,
                    returncode=proc.returncode,
                    success=False,
                    duration_seconds=elapsed,
                    stdout=stdout_text,
                    stderr=stderr_text,
                    output_path=str(output_path),
                    error_category=FfmpegErrorCategory.PERMISSION_OR_IO,
                    error_message=f"Expected output file missing or empty: '{output_path}'",
                )
                raise FfmpegExecutionError(res)

        return FfmpegExecutionResult(
            command=full_cmd,
            returncode=0,
            success=True,
            duration_seconds=elapsed,
            stdout=stdout_text,
            stderr=stderr_text,
            output_path=str(output_path) if output_path else None,
        )
