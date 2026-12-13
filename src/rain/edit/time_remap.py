"""Speed control, reverse playback, freeze frames, and chained audio atempo."""

from __future__ import annotations


def build_atempo_chain(speed: float) -> list[str]:
    """Build chained FFmpeg `atempo` filters for any speed in (0.1, 16.0]."""
    if speed <= 0:
        raise ValueError("Speed must be positive.")
    filters: list[str] = []
    rem = speed
    while rem >= 2.0 - 1e-6:
        filters.append("atempo=2.0")
        rem /= 2.0
    while rem <= 0.5 + 1e-6:
        filters.append("atempo=0.5")
        rem /= 0.5
    if abs(rem - 1.0) > 1e-4:
        filters.append(f"atempo={rem:.4f}")
    return filters


def build_video_time_filters(
    *,
    speed: float = 1.0,
    reverse: bool = False,
    freeze_end_seconds: float = 0.0,
) -> list[str]:
    """Build FFmpeg video time-remapping filters (frame-duplication/drop, no fake AI interp claims)."""
    filters: list[str] = []
    if reverse:
        filters.append("reverse")
    if abs(speed - 1.0) > 1e-4:
        filters.append(f"setpts=PTS/{speed:.4f}")
    if freeze_end_seconds > 0.0:
        filters.append(f"tpad=stop_mode=clone:stop_duration={freeze_end_seconds:.3f}")
    return filters


def build_audio_time_filters(*, speed: float = 1.0, reverse: bool = False) -> list[str]:
    filters: list[str] = []
    if reverse:
        filters.append("areverse")
    filters.extend(build_atempo_chain(speed))
    return filters
