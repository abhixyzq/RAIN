"""Thumbnail and contact-sheet extraction using FFmpeg."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from rain.core.security import assert_not_source_media, validate_local_path
from rain.media.assets import compute_fast_fingerprint
from rain.media.ffmpeg import FfmpegRunner
from rain.media.scanner import inspect_media_file


class ThumbnailResult(BaseModel):
    """Result of single thumbnail or contact sheet extraction."""

    source_path: str
    output_path: str
    timestamp_seconds: float | None = None
    width: int
    cache_hit: bool


def extract_thumbnail(
    source_path: Path | str,
    cache_dir: Path,
    *,
    timestamp_seconds: float | None = None,
    width: int = 480,
    force: bool = False,
    runner: FfmpegRunner | None = None,
) -> ThumbnailResult:
    """Extract a cached PNG thumbnail at a specific timestamp."""
    resolved_src = validate_local_path(source_path, must_exist=True)
    cache_root = cache_dir.resolve()
    cache_root.mkdir(parents=True, exist_ok=True)

    ff = runner or FfmpegRunner()
    inspection = inspect_media_file(resolved_src, runner=ff)
    if inspection.status != "valid" or inspection.media_type not in {"video", "image"}:
        raise ValueError(f"Thumbnail extraction requires valid video or image: '{resolved_src}'")

    dur = inspection.duration_seconds or 0.0
    ts = timestamp_seconds if timestamp_seconds is not None else round(min(max(dur * 0.1, 0.0), max(dur - 0.1, 0.0)), 3)
    ts = max(0.0, ts)

    fp = compute_fast_fingerprint(resolved_src)
    out_path = (cache_root / f"{resolved_src.stem}_{fp[:12]}_t{ts:.2f}_w{width}.png").resolve()
    assert_not_source_media(out_path, [resolved_src])

    if not force and out_path.is_file() and out_path.stat().st_size > 0:
        return ThumbnailResult(
            source_path=str(resolved_src),
            output_path=str(out_path),
            timestamp_seconds=ts,
            width=width,
            cache_hit=True,
        )

    args = [
        "-y",
        "-ss",
        f"{ts:.3f}",
        "-i",
        str(resolved_src),
        "-frames:v",
        "1",
        "-vf",
        f"scale={width}:-2",
        str(out_path),
    ]
    ff.run_ffmpeg(args, output_path=out_path, timeout=30.0)
    return ThumbnailResult(
        source_path=str(resolved_src),
        output_path=str(out_path),
        timestamp_seconds=ts,
        width=width,
        cache_hit=False,
    )


def generate_contact_sheet(
    source_path: Path | str,
    cache_dir: Path,
    *,
    columns: int = 4,
    rows: int = 2,
    tile_width: int = 320,
    runner: FfmpegRunner | None = None,
) -> ThumbnailResult:
    """Generate a tiled PNG contact sheet across the duration of a video."""
    resolved_src = validate_local_path(source_path, must_exist=True)
    cache_root = cache_dir.resolve()
    cache_root.mkdir(parents=True, exist_ok=True)

    ff = runner or FfmpegRunner()
    inspection = inspect_media_file(resolved_src, runner=ff)
    if inspection.status != "valid" or inspection.media_type != "video":
        raise ValueError(f"Contact sheet requires valid video: '{resolved_src}'")

    total_frames = max(1, columns * rows)
    dur = max(inspection.duration_seconds or 1.0, 0.2)
    fps_expr = f"{total_frames}/{dur:.4f}"

    fp = compute_fast_fingerprint(resolved_src)
    out_path = (cache_root / f"{resolved_src.stem}_{fp[:12]}_sheet_{columns}x{rows}.png").resolve()
    assert_not_source_media(out_path, [resolved_src])

    vf = f"fps={fps_expr},scale={tile_width}:-2,tile={columns}x{rows}"
    args = ["-y", "-i", str(resolved_src), "-frames:v", "1", "-vf", vf, str(out_path)]
    ff.run_ffmpeg(args, output_path=out_path, timeout=60.0)

    return ThumbnailResult(
        source_path=str(resolved_src),
        output_path=str(out_path),
        timestamp_seconds=None,
        width=tile_width * columns,
        cache_hit=False,
    )
