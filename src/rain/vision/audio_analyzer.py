"""Deterministic audio intelligence: loudness, noise floor, speech activity, and beat/tempo estimation."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from rain.media.ffmpeg import FfmpegRunner
from rain.media.waveform import extract_waveform
from rain.vision.schemas import AnalysisProvenance, AudioAnalysis


def analyze_audio_signal(
    source_path: Path | str,
    *,
    asset_id: str,
    runner: FfmpegRunner | None = None,
) -> AudioAnalysis:
    """Perform deterministic audio DSP analysis without requiring cloud or STT models."""
    wf = extract_waveform(source_path, bucket_count=160, runner=runner)
    merged_peaks = np.max(np.array(wf.channel_peaks), axis=0) if wf.channel_peaks else np.array([0.0])

    # Estimate noise floor from 10th percentile energy
    p10 = float(np.percentile(merged_peaks, 10))
    noise_floor_db = round(20.0 * math.log10(max(p10, 1e-9)), 2)

    # Speech/signal activity ratio: buckets >= max(0.02, p10 * 2.0)
    thresh = max(0.02, p10 * 2.0)
    active_ratio = round(float(np.mean(merged_peaks >= thresh)), 3)

    # Simple onset peak picking across buckets for tempo estimation
    step_sec = wf.duration_seconds / max(1, len(merged_peaks))
    flux = np.diff(merged_peaks, prepend=merged_peaks[0])
    onset_indices = np.where(flux > max(0.08, float(np.std(flux)) * 1.5))[0]
    onsets = [round(float(i * step_sec), 3) for i in onset_indices]

    est_bpm: float | None = None
    if len(onsets) >= 4:
        intervals = np.diff(onsets)
        valid_iv = intervals[(intervals >= 0.25) & (intervals <= 1.5)]
        if len(valid_iv) >= 2:
            med_iv = float(np.median(valid_iv))
            est_bpm = round(60.0 / med_iv, 1)

    return AudioAnalysis(
        asset_id=asset_id,
        duration_seconds=wf.duration_seconds,
        channels=wf.channels,
        sample_rate=wf.sample_rate,
        peak_dbfs=wf.peak_dbfs,
        rms_dbfs=wf.rms_dbfs,
        clipping_detected=(wf.peak_dbfs >= -0.5),
        estimated_noise_floor_dbfs=noise_floor_db,
        silence_intervals=[s.model_dump() for s in wf.silence_intervals],
        speech_activity_ratio=active_ratio,
        estimated_bpm=est_bpm,
        onset_timestamps=onsets[:50],
        provenance=AnalysisProvenance(
            method="deterministic_audio",
            model_id="ffmpeg_dsp_v1",
            is_measured=True,
            confidence=1.0,
            uncertainty_notes="Signal-level metrics only; speech_activity_ratio and BPM are energy-based estimates.",
        ),
    )
