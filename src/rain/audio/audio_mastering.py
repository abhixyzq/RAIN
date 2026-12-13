"""Configurable Audio Mastering & Post-Master Loudness Verification."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from rain.audio.audio_analysis import analyze_audio_signal
from rain.audio.schemas import AudioMasteringReport
from rain.core.security import assert_not_source_media, validate_local_path
from rain.media.ffmpeg import FfmpegRunner


class MasteringProfile(BaseModel):
    """Export mastering target profile."""

    name: str = "streaming_web"
    target_lufs: float = Field(default=-14.0, ge=-24.0, le=-9.0)
    target_true_peak_dbtp: float = Field(default=-1.0, ge=-6.0, le=-0.1)
    sample_rate: int = 48000


MASTERING_PRESETS: dict[str, MasteringProfile] = {
    "streaming_web": MasteringProfile(name="streaming_web", target_lufs=-14.0, target_true_peak_dbtp=-1.0),
    "broadcast_ebu": MasteringProfile(name="broadcast_ebu", target_lufs=-23.0, target_true_peak_dbtp=-1.0),
    "podcast_speech": MasteringProfile(name="podcast_speech", target_lufs=-16.0, target_true_peak_dbtp=-1.5),
}


def master_audio(
    input_path: Path | str,
    output_path: Path | str,
    *,
    profile: MasteringProfile | None = None,
    runner: FfmpegRunner | None = None,
) -> AudioMasteringReport:
    """Apply compression, true-peak limiting, and EBU R128 loudness normalization, then verify output."""
    prof = profile or MASTERING_PRESETS["streaming_web"]
    in_p = validate_local_path(input_path, must_exist=True)
    out_p = validate_local_path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    assert_not_source_media(out_p, [in_p])

    r = runner or FfmpegRunner()
    chain = [
        "acompressor=threshold=-18dB:ratio=2.5:attack=15:release=150",
        f"loudnorm=I={prof.target_lufs:.1f}:TP={prof.target_true_peak_dbtp:.1f}:LRA=8",
        "alimiter=limit=0.95",
    ]
    r.run_ffmpeg(
        ["-y", "-i", str(in_p), "-vn", "-af", ",".join(chain), "-ar", str(prof.sample_rate), str(out_p)],
        output_path=out_p,
        timeout=90.0,
    )
    post = analyze_audio_signal(out_p, runner=r)
    within = (
        post.integrated_lufs is not None
        and abs(post.integrated_lufs - prof.target_lufs) <= 2.0
        and post.peak_dbfs <= 0.0
    )
    return AudioMasteringReport(
        output_path=str(out_p),
        target_lufs=prof.target_lufs,
        target_true_peak_dbtp=prof.target_true_peak_dbtp,
        measured_lufs=post.integrated_lufs,
        measured_peak_dbfs=post.peak_dbfs,
        within_tolerance=within,
        processing_chain=chain,
    )
