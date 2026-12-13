"""Music Intelligence: Onset & Beat Detection, Tempo Estimation, and Beat-Sync Alignment."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.signal import find_peaks

from rain.audio.audio_analysis import load_pcm_mono_and_stereo
from rain.audio.schemas import BeatEvent, MusicAnalysis
from rain.core.security import validate_local_path
from rain.media.ffmpeg import FfmpegRunner


def analyze_music_beats(
    audio_path: Path | str,
    *,
    asset_id: str | None = None,
    runner: FfmpegRunner | None = None,
) -> MusicAnalysis:
    """Detect musical onsets, beat timestamps, and tempo confidence using spectral-energy flux."""
    ap = validate_local_path(audio_path, must_exist=True)
    aid = asset_id or ap.stem
    pcm, sr = load_pcm_mono_and_stereo(ap, sample_rate=22050, runner=runner)
    mono = pcm.mean(axis=1) if pcm.shape[1] > 1 else pcm[:, 0]
    dur = round(len(mono) / float(sr), 4)

    hop = 512
    n_frames = max(1, (len(mono) - hop) // hop)
    frames = np.lib.stride_tricks.sliding_window_view(mono, hop)[::hop][:n_frames]
    energy = np.sqrt(np.mean(frames ** 2, axis=1))
    flux = np.maximum(0.0, np.diff(energy, prepend=energy[0]))
    if float(np.max(flux)) > 1e-8:
        flux_norm = flux / float(np.max(flux))
    else:
        flux_norm = flux

    min_dist_frames = max(1, int(0.25 * sr / hop))  # <= 240 BPM
    peaks, props = find_peaks(flux_norm, height=0.22, distance=min_dist_frames)
    beats: list[BeatEvent] = []
    for idx, p in enumerate(peaks):
        ts = round(float(p * hop) / float(sr), 3)
        strength = round(float(flux_norm[p]), 3)
        beats.append(BeatEvent(timestamp_sec=ts, strength=strength, is_downbeat=(idx % 4 == 0)))

    bpm = None
    conf = 0.0
    if len(beats) >= 3:
        iois = np.diff([b.timestamp_sec for b in beats])
        valid_iois = iois[(iois >= 0.25) & (iois <= 2.0)]
        if len(valid_iois) >= 2:
            med_ioi = float(np.median(valid_iois))
            bpm = round(60.0 / med_ioi, 1)
            cv = float(np.std(valid_iois) / max(1e-6, med_ioi))
            conf = round(max(0.0, min(1.0, 1.0 - cv)), 3)

    # 2-second energy segments
    seg_len = max(1, int(2.0 * sr / hop))
    energy_segs: list[dict[str, float]] = []
    for s in range(0, len(energy), seg_len):
        chunk = energy[s : s + seg_len]
        energy_segs.append(
            {
                "start_sec": round(s * hop / float(sr), 2),
                "rms": round(float(np.mean(chunk)), 4),
            }
        )

    return MusicAnalysis(
        asset_id=aid,
        duration_seconds=dur,
        estimated_bpm=bpm,
        bpm_confidence=conf,
        beats=beats,
        energy_segments=energy_segs,
    )


def snap_cut_times_to_beats(
    cut_times_sec: list[float],
    beats: list[BeatEvent],
    *,
    max_shift_sec: float = 0.35,
) -> list[float]:
    """Align cut timestamps to nearest measured beat within `max_shift_sec` without forcing unnatural shifts."""
    if not beats:
        return list(cut_times_sec)
    beat_ts = np.array([b.timestamp_sec for b in beats], dtype=np.float64)
    aligned: list[float] = []
    for ct in cut_times_sec:
        diffs = np.abs(beat_ts - ct)
        best_idx = int(np.argmin(diffs))
        if float(diffs[best_idx]) <= max_shift_sec:
            aligned.append(round(float(beat_ts[best_idx]), 3))
        else:
            aligned.append(round(ct, 3))
    return aligned
