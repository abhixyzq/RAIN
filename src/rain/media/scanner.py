"""FFprobe-based local media scanner with corrupted/edge-case resilience."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from rain.core.security import SecurityViolationError, validate_local_path
from rain.media.ffmpeg import FfmpegExecutionError, FfmpegRunner

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".mxf", ".ts", ".m4v"}
AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".aac", ".m4a", ".ogg", ".opus"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}
SUBTITLE_EXTENSIONS = {".srt", ".vtt", ".ass", ".ssa"}


class StreamInfo(BaseModel):
    """Normalized metadata for a single media stream."""

    index: int
    codec_type: str
    codec_name: str | None = None
    width: int | None = None
    height: int | None = None
    frame_rate: str | None = None
    avg_frame_rate: str | None = None
    pixel_format: str | None = None
    sample_rate: int | None = None
    channels: int | None = None
    duration_seconds: float | None = None


class MediaInspection(BaseModel):
    """Comprehensive, untrusted-data-safe media inspection result."""

    file_name: str
    file_path: str
    file_size_bytes: int = 0
    mtime_iso: str | None = None
    media_type: Literal["video", "audio", "image", "subtitle", "unknown"] = "unknown"
    status: Literal["valid", "corrupted", "empty", "unsupported", "missing"] = "valid"
    error: str = ""

    format_name: str | None = None
    duration_seconds: float | None = None
    bitrate_bps: int | None = None

    video_codec: str | None = None
    audio_codec: str | None = None
    width: int | None = None
    height: int | None = None
    frame_rate: str | None = None
    avg_frame_rate: str | None = None
    is_variable_frame_rate: bool = False
    sample_aspect_ratio: str | None = None
    display_aspect_ratio: str | None = None
    pixel_format: str | None = None
    color_space: str | None = None
    color_transfer: str | None = None
    color_primaries: str | None = None
    is_hdr: bool = False
    rotation_degrees: int = 0

    audio_channels: int | None = None
    audio_sample_rate: int | None = None
    streams: list[StreamInfo] = Field(default_factory=list)


def _parse_fraction_float(raw: str | None) -> float | None:
    if not raw or raw in {"0/0", "N/A"}:
        return None
    try:
        return float(Fraction(raw))
    except (ValueError, ZeroDivisionError):
        return None


def _extract_rotation(stream: dict[str, Any]) -> int:
    tags = stream.get("tags") or {}
    if isinstance(tags, dict) and "rotate" in tags:
        try:
            return int(float(str(tags["rotate"]))) % 360
        except ValueError:
            pass
    for sd in stream.get("side_data_list") or []:
        if isinstance(sd, dict) and "rotation" in sd:
            try:
                return int(float(str(sd["rotation"]))) % 360
            except ValueError:
                pass
    return 0


def _classify_extension(path: Path) -> Literal["video", "audio", "image", "subtitle", "unknown"]:
    ext = path.suffix.lower()
    if ext in VIDEO_EXTENSIONS:
        return "video"
    if ext in AUDIO_EXTENSIONS:
        return "audio"
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in SUBTITLE_EXTENSIONS:
        return "subtitle"
    return "unknown"


def inspect_media_file(
    file_path: Path | str,
    *,
    runner: FfmpegRunner | None = None,
    approved_roots: list[Path] | None = None,
) -> MediaInspection:
    """Inspect a single local media file safely using FFprobe."""
    try:
        resolved = validate_local_path(file_path, approved_roots=approved_roots, must_exist=False)
    except SecurityViolationError as exc:
        return MediaInspection(
            file_name=Path(file_path).name,
            file_path=str(file_path),
            status="unsupported",
            error=str(exc),
        )

    if not resolved.exists() or not resolved.is_file():
        return MediaInspection(
            file_name=resolved.name,
            file_path=str(resolved),
            status="missing",
            error="File does not exist.",
        )

    stat = resolved.stat()
    mtime_iso = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
    ext_type = _classify_extension(resolved)

    if stat.st_size == 0:
        return MediaInspection(
            file_name=resolved.name,
            file_path=str(resolved),
            file_size_bytes=0,
            mtime_iso=mtime_iso,
            media_type=ext_type,
            status="empty",
            error="File is empty (0 bytes).",
        )

    if ext_type == "subtitle":
        return MediaInspection(
            file_name=resolved.name,
            file_path=str(resolved),
            file_size_bytes=stat.st_size,
            mtime_iso=mtime_iso,
            media_type="subtitle",
            format_name=resolved.suffix.lstrip(".").lower(),
            status="valid",
        )

    ff = runner or FfmpegRunner()
    try:
        probe = ff.run_ffprobe(resolved)
    except FfmpegExecutionError as exc:
        return MediaInspection(
            file_name=resolved.name,
            file_path=str(resolved),
            file_size_bytes=stat.st_size,
            mtime_iso=mtime_iso,
            media_type=ext_type,
            status="corrupted" if ext_type != "unknown" else "unsupported",
            error=exc.result.error_message,
        )

    raw_streams = probe.get("streams") or []
    raw_format = probe.get("format") or {}
    if not raw_streams:
        return MediaInspection(
            file_name=resolved.name,
            file_path=str(resolved),
            file_size_bytes=stat.st_size,
            mtime_iso=mtime_iso,
            media_type=ext_type,
            status="corrupted",
            error="No media streams found in file.",
        )

    streams: list[StreamInfo] = []
    video_stream: dict[str, Any] | None = None
    audio_stream: dict[str, Any] | None = None

    for s in raw_streams:
        ctype = str(s.get("codec_type", "unknown"))
        sr = s.get("sample_rate")
        dur = s.get("duration")
        streams.append(
            StreamInfo(
                index=int(s.get("index", 0)),
                codec_type=ctype,
                codec_name=s.get("codec_name"),
                width=s.get("width"),
                height=s.get("height"),
                frame_rate=s.get("r_frame_rate"),
                avg_frame_rate=s.get("avg_frame_rate"),
                pixel_format=s.get("pix_fmt"),
                sample_rate=int(sr) if sr and str(sr).isdigit() else None,
                channels=s.get("channels"),
                duration_seconds=float(dur) if dur is not None else None,
            )
        )
        if ctype == "video" and video_stream is None:
            video_stream = s
        elif ctype == "audio" and audio_stream is None:
            audio_stream = s

    # Determine effective media type
    media_type = ext_type
    if media_type == "unknown":
        if video_stream is not None:
            media_type = "video"
        elif audio_stream is not None:
            media_type = "audio"

    fmt_dur = raw_format.get("duration")
    fmt_br = raw_format.get("bit_rate")
    duration_seconds = float(fmt_dur) if fmt_dur is not None else None
    bitrate_bps = int(fmt_br) if fmt_br and str(fmt_br).isdigit() else None

    r_fps = video_stream.get("r_frame_rate") if video_stream else None
    avg_fps = video_stream.get("avg_frame_rate") if video_stream else None
    r_val = _parse_fraction_float(r_fps)
    avg_val = _parse_fraction_float(avg_fps)
    is_vfr = bool(
        media_type == "video"
        and r_val is not None
        and avg_val is not None
        and r_val > 0
        and abs(r_val - avg_val) > 0.25
    )

    color_transfer = video_stream.get("color_transfer") if video_stream else None
    color_primaries = video_stream.get("color_primaries") if video_stream else None
    is_hdr = bool(
        color_transfer in {"smpte2084", "arib-std-b67"}
        or color_primaries == "bt2020"
    )

    return MediaInspection(
        file_name=resolved.name,
        file_path=str(resolved),
        file_size_bytes=stat.st_size,
        mtime_iso=mtime_iso,
        media_type=media_type,
        status="valid",
        format_name=raw_format.get("format_name"),
        duration_seconds=duration_seconds,
        bitrate_bps=bitrate_bps,
        video_codec=video_stream.get("codec_name") if video_stream else None,
        audio_codec=audio_stream.get("codec_name") if audio_stream else None,
        width=video_stream.get("width") if video_stream else None,
        height=video_stream.get("height") if video_stream else None,
        frame_rate=r_fps,
        avg_frame_rate=avg_fps,
        is_variable_frame_rate=is_vfr,
        sample_aspect_ratio=video_stream.get("sample_aspect_ratio") if video_stream else None,
        display_aspect_ratio=video_stream.get("display_aspect_ratio") if video_stream else None,
        pixel_format=video_stream.get("pix_fmt") if video_stream else None,
        color_space=video_stream.get("color_space") if video_stream else None,
        color_transfer=color_transfer,
        color_primaries=color_primaries,
        is_hdr=is_hdr,
        rotation_degrees=_extract_rotation(video_stream) if video_stream else 0,
        audio_channels=audio_stream.get("channels") if audio_stream else None,
        audio_sample_rate=(
            int(audio_stream["sample_rate"])
            if audio_stream and str(audio_stream.get("sample_rate", "")).isdigit()
            else None
        ),
        streams=streams,
    )


def scan_media_folder(
    folder: Path | str,
    *,
    recursive: bool = True,
    runner: FfmpegRunner | None = None,
    approved_roots: list[Path] | None = None,
    max_workers: int | None = None,
) -> list[MediaInspection]:
    """Scan a local folder for supported media files using bounded parallelism."""
    resolved_dir = validate_local_path(folder, approved_roots=approved_roots, must_exist=True)
    if not resolved_dir.is_dir():
        raise NotADirectoryError(f"Scan target is not a directory: '{resolved_dir}'")

    supported_exts = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS | IMAGE_EXTENSIONS | SUBTITLE_EXTENSIONS
    iterator = resolved_dir.rglob("*") if recursive else resolved_dir.iterdir()
    files = sorted(p for p in iterator if p.is_file() and p.suffix.lower() in supported_exts)

    ff = runner or FfmpegRunner()
    workers = max_workers or min(4, max(1, (os.cpu_count() or 2) // 2))
    if not files:
        return []

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(
            pool.map(
                lambda p: inspect_media_file(p, runner=ff, approved_roots=approved_roots),
                files,
            )
        )
