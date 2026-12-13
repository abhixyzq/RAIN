"""2-Pass FFmpeg VidStab Video Stabilization with before/after motion measurement."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from rain.core.security import assert_not_source_media, validate_local_path
from rain.media.ffmpeg import FfmpegRunner
from rain.vision.motion_analyzer import analyze_video_motion


class StabilizationResult(BaseModel):
    """Result of 2-pass VidStab stabilization with measured before/after shake."""

    source_path: str
    output_path: str
    shakiness: int
    smoothing: int
    zoom_percent: float
    shake_before: float
    shake_after: float
    crop_disclosure: str


def _escape_vidstab_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:")


def stabilize_video(
    source_path: Path | str,
    output_path: Path | str,
    cache_dir: Path,
    *,
    shakiness: int = 5,
    smoothing: int = 10,
    zoom: float = 0.0,
    runner: FfmpegRunner | None = None,
) -> StabilizationResult:
    """Run 2-pass FFmpeg vidstabdetect + vidstabtransform without modifying original media."""
    src = validate_local_path(source_path, must_exist=True)
    out = validate_local_path(output_path)
    assert_not_source_media(out, [src])
    out.parent.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    trf_path = (cache_dir / f"{src.stem}_transforms.trf").resolve()
    ff = runner or FfmpegRunner()

    motion_before = analyze_video_motion(src, asset_id=src.stem, sample_count=8)

    # Pass 1: detect transforms
    trf_esc = _escape_vidstab_path(trf_path)
    ff.run_ffmpeg(
        [
            "-y",
            "-i", str(src),
            "-vf", f"vidstabdetect=shakiness={shakiness}:accuracy=15:result='{trf_esc}'",
            "-f", "null", "-",
        ],
        timeout=120.0,
        validate_output=False,
    )

    # Pass 2: transform & encode
    ff.run_ffmpeg(
        [
            "-y",
            "-i", str(src),
            "-vf", f"vidstabtransform=input='{trf_esc}':smoothing={smoothing}:zoom={zoom:.1f}:interpol=bicubic,unsharp=5:5:0.8:3:3:0.4",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            str(out),
        ],
        output_path=out,
        timeout=180.0,
    )

    motion_after = analyze_video_motion(out, asset_id=out.stem, sample_count=8)
    return StabilizationResult(
        source_path=str(src),
        output_path=str(out),
        shakiness=shakiness,
        smoothing=smoothing,
        zoom_percent=zoom,
        shake_before=motion_before.shake_score,
        shake_after=motion_after.shake_score,
        crop_disclosure=f"VidStab applied smoothing={smoothing} with adaptive border crop/zoom={zoom}%.",
    )
