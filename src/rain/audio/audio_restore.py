"""Audio Restoration & Voice Enhancement via FFmpeg Classical DSP (Before/After Verified)."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from rain.audio.audio_analysis import analyze_audio_signal
from rain.audio.schemas import AudioSignalReport
from rain.core.security import assert_not_source_media, validate_local_path
from rain.media.ffmpeg import FfmpegRunner


class VoiceEnhanceConfig(BaseModel):
    """Configurable speech & restoration DSP chain (classical FFmpeg filters)."""

    highpass_hz: int = Field(default=80, ge=20, le=300)
    lowpass_hz: int = Field(default=16000, ge=4000, le=22000)
    noise_reduction_db: float = Field(default=12.0, ge=0.0, le=30.0)
    hum_notch_hz: int | None = Field(default=None)  # 50 or 60
    presence_boost_db: float = Field(default=2.5, ge=-6.0, le=9.0)
    compressor_ratio: float = Field(default=3.0, ge=1.0, le=10.0)
    target_lufs: float = Field(default=-16.0, ge=-24.0, le=-10.0)


class RestorationResult(BaseModel):
    """Before/after signal measurements for restoration/voice enhancement."""

    output_path: str
    before: AudioSignalReport
    after: AudioSignalReport
    filter_chain: list[str]
    is_ai_model: bool = False


def enhance_and_restore_audio(
    input_path: Path | str,
    output_path: Path | str,
    *,
    config: VoiceEnhanceConfig | None = None,
    runner: FfmpegRunner | None = None,
) -> RestorationResult:
    """Apply non-destructive FFmpeg restoration & voice enhancement and return before/after metrics."""
    cfg = config or VoiceEnhanceConfig()
    in_p = validate_local_path(input_path, must_exist=True)
    out_p = validate_local_path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    assert_not_source_media(out_p, [in_p])

    r = runner or FfmpegRunner()
    before = analyze_audio_signal(in_p, runner=r)

    filters: list[str] = [
        f"highpass=f={cfg.highpass_hz}",
        f"lowpass=f={cfg.lowpass_hz}",
    ]
    if cfg.hum_notch_hz in (50, 60):
        filters.append(f"bandreject=f={cfg.hum_notch_hz}:width_type=q:w=10")
    if cfg.noise_reduction_db > 0:
        filters.append(f"afftdn=nr={cfg.noise_reduction_db:.1f}:nf=-35")
    if abs(cfg.presence_boost_db) > 0.1:
        filters.append(f"equalizer=f=3200:t=q:w=1.2:g={cfg.presence_boost_db:.1f}")
    filters.append(f"acompressor=threshold=-20dB:ratio={cfg.compressor_ratio:.1f}:attack=10:release=120")
    filters.append(f"loudnorm=I={cfg.target_lufs:.1f}:TP=-1.5:LRA=9")

    r.run_ffmpeg(
        ["-y", "-i", str(in_p), "-vn", "-af", ",".join(filters), "-ar", "48000", str(out_p)],
        output_path=out_p,
        timeout=90.0,
    )
    after = analyze_audio_signal(out_p, runner=r)
    return RestorationResult(
        output_path=str(out_p),
        before=before,
        after=after,
        filter_chain=filters,
        is_ai_model=False,
    )
