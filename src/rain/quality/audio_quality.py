"""Audio & A/V Sync Quality Inspection (Integrates Phase 08 Signal Analysis)."""

from __future__ import annotations

from pathlib import Path

from rain.audio.audio_analysis import analyze_audio_signal
from rain.media.ffmpeg import FfmpegRunner
from rain.quality.schemas import QualityDefect, QualityEvidence, QualityMetric, QualityProfile


def inspect_audio_quality(
    media_path: Path | str,
    profile: QualityProfile,
    *,
    runner: FfmpegRunner | None = None,
) -> tuple[list[QualityMetric], list[QualityDefect]]:
    """Measure integrated LUFS, peak dBFS, clipping, and silence ratios."""
    sig = analyze_audio_signal(media_path, runner=runner)
    lufs = sig.integrated_lufs
    lufs_ok = lufs is not None and abs(lufs - profile.target_lufs) <= profile.lufs_tolerance
    peak_ok = sig.peak_dbfs <= profile.max_peak_dbfs and sig.clipping_samples == 0

    metrics = [
        QualityMetric(name="audio_peak_dbfs", value=sig.peak_dbfs, unit="dBFS", passed=peak_ok),
        QualityMetric(name="audio_clipping_samples", value=float(sig.clipping_samples), passed=sig.clipping_samples == 0),
        QualityMetric(name="audio_duration_sec", value=sig.duration_seconds, unit="s"),
    ]
    if lufs is not None:
        metrics.append(QualityMetric(name="audio_integrated_lufs", value=lufs, unit="LUFS", passed=lufs_ok))

    defects: list[QualityDefect] = []
    if sig.clipping_samples > 0 or sig.peak_dbfs > profile.max_peak_dbfs:
        defects.append(
            QualityDefect(
                category="AUDIO",
                severity="HIGH",
                summary=f"Audio clipping or excessive peak detected ({sig.peak_dbfs} dBFS, {sig.clipping_samples} clipped samples).",
                evidence=QualityEvidence(
                    source="MEASURED",
                    asset_or_ref=str(media_path),
                    measured_value=sig.peak_dbfs,
                    expected_value=f"<= {profile.max_peak_dbfs} dBFS",
                ),
                auto_repairable=True,
                suggested_operations=["attenuate_audio_gain", "normalize_audio_loudness"],
            )
        )
    if lufs is not None and not lufs_ok:
        defects.append(
            QualityDefect(
                category="AUDIO",
                severity="MEDIUM",
                summary=f"Audio loudness {lufs} LUFS deviates from target {profile.target_lufs} ± {profile.lufs_tolerance} LUFS.",
                evidence=QualityEvidence(
                    source="MEASURED",
                    asset_or_ref=str(media_path),
                    measured_value=lufs,
                    expected_value=profile.target_lufs,
                ),
                auto_repairable=True,
                suggested_operations=["normalize_audio_loudness"],
            )
        )
    return metrics, defects
