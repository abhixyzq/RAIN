"""Audio waveform extraction, peak metadata, and silence analysis using FFmpeg."""

from __future__ import annotations

import math
import re
import struct
import subprocess
from pathlib import Path

from pydantic import BaseModel, Field

from rain.core.security import validate_local_path
from rain.media.ffmpeg import FfmpegExecutionError, FfmpegRunner
from rain.media.scanner import inspect_media_file

_SILENCE_START = re.compile(r"silence_start:\s*([0-9.]+)")
_SILENCE_END = re.compile(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)")


class SilenceInterval(BaseModel):
    """Detected silence range in an audio stream."""

    start_seconds: float
    end_seconds: float
    duration_seconds: float


class WaveformData(BaseModel):
    """Structured multi-channel audio waveform and peak metadata."""

    source_path: str
    duration_seconds: float
    sample_rate: int
    channels: int
    bucket_count: int
    channel_peaks: list[list[float]] = Field(default_factory=list)
    peak_dbfs: float
    rms_dbfs: float
    silence_intervals: list[SilenceInterval] = Field(default_factory=list)


def extract_waveform(
    source_path: Path | str,
    *,
    bucket_count: int = 120,
    silence_threshold_db: float = -35.0,
    min_silence_seconds: float = 0.4,
    runner: FfmpegRunner | None = None,
) -> WaveformData:
    """Extract normalized multi-channel waveform peaks and silence intervals."""
    resolved_src = validate_local_path(source_path, must_exist=True)
    ff = runner or FfmpegRunner()
    inspection = inspect_media_file(resolved_src, runner=ff)
    if inspection.status != "valid" or not inspection.audio_codec:
        raise ValueError(f"Waveform extraction requires a media file with an audio stream: '{resolved_src}'")

    channels = max(1, inspection.audio_channels or 1)
    target_sr = 8000
    duration = max(inspection.duration_seconds or 0.0, 0.01)

    if not ff.ffmpeg_path:
        raise RuntimeError("ffmpeg binary not found.")

    # 1. Extract raw float32 PCM samples via stdout
    pcm_cmd = [
        ff.ffmpeg_path,
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-i",
        str(resolved_src),
        "-vn",
        "-ac",
        str(channels),
        "-ar",
        str(target_sr),
        "-f",
        "f32le",
        "-acodec",
        "pcm_f32le",
        "pipe:1",
    ]
    proc = subprocess.run(pcm_cmd, capture_output=True, timeout=60.0, shell=False, check=False)
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(f"Failed to decode audio PCM for waveform: {proc.stderr.decode('utf-8', 'replace')}")

    raw = proc.stdout
    total_floats = len(raw) // 4
    total_frames = max(1, total_floats // channels)
    samples = struct.unpack(f"<{total_floats}f", raw[: total_floats * 4])

    eff_buckets = max(1, min(bucket_count, total_frames))
    frames_per_bucket = max(1, total_frames // eff_buckets)

    channel_peaks: list[list[float]] = [[] for _ in range(channels)]
    global_peak = 0.0
    sum_squares = 0.0

    for b in range(eff_buckets):
        f_start = b * frames_per_bucket
        f_end = total_frames if b == eff_buckets - 1 else min(total_frames, (b + 1) * frames_per_bucket)
        for ch in range(channels):
            peak = 0.0
            for f_idx in range(f_start, f_end):
                idx = f_idx * channels + ch
                if idx < total_floats:
                    val = abs(samples[idx])
                    if val > peak:
                        peak = val
                    if val > global_peak:
                        global_peak = val
                    sum_squares += val * val
            channel_peaks[ch].append(round(min(peak, 1.0), 4))

    rms = math.sqrt(sum_squares / max(1, total_floats))
    peak_dbfs = round(20.0 * math.log10(max(global_peak, 1e-9)), 2)
    rms_dbfs = round(20.0 * math.log10(max(rms, 1e-9)), 2)

    # 2. Run silencedetect
    silence_intervals: list[SilenceInterval] = []
    try:
        sil_res = ff.run_ffmpeg(
            [
                "-i",
                str(resolved_src),
                "-af",
                f"silencedetect=noise={silence_threshold_db}dB:d={min_silence_seconds}",
                "-f",
                "null",
                "-",
            ],
            timeout=60.0,
            validate_output=False,
        )
        pending_start: float | None = None
        for line in sil_res.stderr.splitlines():
            m_start = _SILENCE_START.search(line)
            if m_start:
                pending_start = float(m_start.group(1))
                continue
            m_end = _SILENCE_END.search(line)
            if m_end:
                end_t = float(m_end.group(1))
                dur_t = float(m_end.group(2))
                start_t = pending_start if pending_start is not None else max(0.0, end_t - dur_t)
                silence_intervals.append(
                    SilenceInterval(
                        start_seconds=round(start_t, 3),
                        end_seconds=round(end_t, 3),
                        duration_seconds=round(dur_t, 3),
                    )
                )
                pending_start = None
    except FfmpegExecutionError:
        pass

    return WaveformData(
        source_path=str(resolved_src),
        duration_seconds=duration,
        sample_rate=target_sr,
        channels=channels,
        bucket_count=eff_buckets,
        channel_peaks=channel_peaks,
        peak_dbfs=peak_dbfs,
        rms_dbfs=rms_dbfs,
        silence_intervals=silence_intervals,
    )
