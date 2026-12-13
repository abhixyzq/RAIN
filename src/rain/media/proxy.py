"""Proxy media workflow: 360p/540p/720p preview generation, cache validation, and HW->SW fallback."""

from __future__ import annotations

import json
from enum import Enum
from pathlib import Path

from pydantic import BaseModel

from rain.core.logging import get_logger
from rain.core.security import assert_not_source_media, atomic_write_text, validate_local_path
from rain.media.assets import compute_fast_fingerprint
from rain.media.ffmpeg import FfmpegExecutionError, FfmpegRunner
from rain.media.hwaccel import test_hardware_acceleration
from rain.media.scanner import inspect_media_file

logger = get_logger("media.proxy")


class ProxyProfile(str, Enum):
    """Supported preview proxy resolution profiles."""

    P360 = "360p"
    P540 = "540p"
    P720 = "720p"


_PROFILE_HEIGHT = {
    ProxyProfile.P360: 360,
    ProxyProfile.P540: 540,
    ProxyProfile.P720: 720,
}


class ProxyResult(BaseModel):
    """Result of proxy generation or cache hit."""

    source_path: str
    proxy_path: str
    profile: ProxyProfile
    codec: str
    encoder_used: str
    cache_hit: bool
    fallback_used: bool = False
    file_size_bytes: int


def is_proxy_cache_valid(source_path: Path, proxy_path: Path, profile: ProxyProfile) -> bool:
    """Return True if proxy and its sidecar metadata match the current source fingerprint."""
    meta_path = proxy_path.with_suffix(".meta.json")
    if not proxy_path.is_file() or proxy_path.stat().st_size == 0 or not meta_path.is_file():
        return False
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return (
            meta.get("source_fingerprint") == compute_fast_fingerprint(source_path)
            and meta.get("profile") == profile.value
        )
    except (OSError, json.JSONDecodeError):
        return False


def create_proxy(
    source_path: Path | str,
    cache_dir: Path,
    *,
    profile: ProxyProfile = ProxyProfile.P540,
    codec: str = "h264",
    force_regenerate: bool = False,
    prefer_hardware: bool = True,
    runner: FfmpegRunner | None = None,
) -> ProxyResult:
    """Generate or reuse a cached preview proxy without modifying the original media."""
    resolved_src = validate_local_path(source_path, must_exist=True)
    cache_root = cache_dir.resolve()
    cache_root.mkdir(parents=True, exist_ok=True)

    fp = compute_fast_fingerprint(resolved_src)
    proxy_name = f"{resolved_src.stem}_{fp[:12]}_{profile.value}.mp4"
    proxy_path = (cache_root / proxy_name).resolve()
    assert_not_source_media(proxy_path, [resolved_src])

    if not force_regenerate and is_proxy_cache_valid(resolved_src, proxy_path, profile):
        return ProxyResult(
            source_path=str(resolved_src),
            proxy_path=str(proxy_path),
            profile=profile,
            codec=codec,
            encoder_used="cached",
            cache_hit=True,
            file_size_bytes=proxy_path.stat().st_size,
        )

    ff = runner or FfmpegRunner()
    inspection = inspect_media_file(resolved_src, runner=ff)
    if inspection.status != "valid" or inspection.media_type != "video":
        raise ValueError(f"Proxy generation requires a valid video file: '{resolved_src}' ({inspection.status})")

    hw_report = test_hardware_acceleration(runner=ff)
    selection = hw_report.preferred_hevc if codec == "hevc" else hw_report.preferred_h264
    encoder = selection.encoder if prefer_hardware else ("libx265" if codec == "hevc" else "libx264")
    fallback_used = not prefer_hardware or selection.fallback_used

    max_h = _PROFILE_HEIGHT[profile]
    scale_filter = f"scale=-2:min(ih\\,{max_h}),format=yuv420p"

    def _build_args(enc: str) -> list[str]:
        args = [
            "-y",
            "-i",
            str(resolved_src),
            "-vf",
            scale_filter,
            "-c:v",
            enc,
            "-g",
            "30",
        ]
        if enc.startswith("libx"):
            args.extend(["-preset", "veryfast", "-crf", "24"])
        else:
            args.extend(["-global_quality", "26"])
        if inspection.audio_codec:
            args.extend(["-c:a", "aac", "-b:a", "128k"])
        else:
            args.append("-an")
        args.extend(["-movflags", "+faststart", str(proxy_path)])
        return args

    used_encoder = encoder
    try:
        ff.run_ffmpeg(
            _build_args(encoder),
            output_path=proxy_path,
            expected_duration_seconds=inspection.duration_seconds,
        )
    except FfmpegExecutionError:
        sw_encoder = "libx265" if codec == "hevc" else "libx264"
        if encoder == sw_encoder:
            raise
        logger.warning("Hardware proxy encoder '%s' failed; falling back to '%s'.", encoder, sw_encoder)
        used_encoder = sw_encoder
        fallback_used = True
        ff.run_ffmpeg(
            _build_args(sw_encoder),
            output_path=proxy_path,
            expected_duration_seconds=inspection.duration_seconds,
        )

    meta = {
        "source_path": str(resolved_src),
        "source_fingerprint": fp,
        "profile": profile.value,
        "encoder": used_encoder,
    }
    atomic_write_text(proxy_path.with_suffix(".meta.json"), json.dumps(meta, indent=2))

    return ProxyResult(
        source_path=str(resolved_src),
        proxy_path=str(proxy_path),
        profile=profile,
        codec=codec,
        encoder_used=used_encoder,
        cache_hit=False,
        fallback_used=fallback_used,
        file_size_bytes=proxy_path.stat().st_size,
    )
