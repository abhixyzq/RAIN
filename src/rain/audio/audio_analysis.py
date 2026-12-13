"""Professional Audio Signal Analysis (Peak, RMS, LUFS, Dynamic Range, Clipping, Silence, Spectrum)."""

from __future__ import annotations

import json
import re
import tempfile
import wave
from pathlib import Path

import numpy as np

from rain.core.security import validate_local_path
from rain.media.ffmpeg import FfmpegRunner
from rain.audio.schemas import AudioAnalysisProvenance, AudioSignalReport

_LOUDNORM_JSON_RE = re.compile(r"\{[^{}]*\"input_i\"[^{}]*\}", re.DOTALL)


def load_pcm_mono_and_stereo(audio_path: Path, *, sample_rate: int = 48000, runner: FfmpegRunner | None = None) -> tuple[np.ndarray, int]:
    """Decode any local audio/video file to float32 stereo/mono PCM via FFmpeg."""
    ap = validate_local_path(audio_path, must_exist=True)
    r = runner or FfmpegRunner()
    with tempfile.TemporaryDirectory() as td:
        wav_p = Path(td) / "decoded.wav"
        r.run_ffmpeg(
            ["-y", "-i", str(ap), "-vn", "-acodec", "pcm_s16le", "-ar", str(sample_rate), str(wav_p)],
            output_path=wav_p,
            timeout=60.0,
        )
        with wave.open(str(wav_p), "rb") as wf:
            ch = wf.getnchannels()
            sr = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
        data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        if ch > 1:
            data = data.reshape(-1, ch)
        else:
            data = data.reshape(-1, 1)
    return data, sr


def measure_integrated_lufs(audio_path: Path, *, runner: FfmpegRunner | None = None) -> float | None:
    """Measure integrated LUFS using FFmpeg EBU R128 `loudnorm` pass."""
    ap = validate_local_path(audio_path, must_exist=True)
    r = runner or FfmpegRunner()
    res = r.run_ffmpeg(
        ["-i", str(ap), "-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
        timeout=60.0,
    )
    m = _LOUDNORM_JSON_RE.search(res.stderr)
    if not m:
        return None
    try:
        val = float(json.loads(m.group(0))["input_i"])
        return None if val <= -99.0 else round(val, 2)
    except Exception:
        return None


def analyze_audio_signal(
    audio_path: Path | str,
    *,
    asset_id: str | None = None,
    runner: FfmpegRunner | None = None,
) -> AudioSignalReport:
    """Compute objective DSP measurements on any local audio/video file."""
    ap = validate_local_path(audio_path, must_exist=True)
    aid = asset_id or ap.stem
    r = runner or FfmpegRunner()
    pcm, sr = load_pcm_mono_and_stereo(ap, sample_rate=48000, runner=r)
    channels = pcm.shape[1]
    duration = round(len(pcm) / float(sr), 4)
    mono = pcm.mean(axis=1) if channels > 1 else pcm[:, 0]

    peak = float(np.max(np.abs(pcm))) if len(pcm) else 0.0
    rms = float(np.sqrt(np.mean(mono ** 2))) if len(mono) else 0.0
    peak_dbfs = round(20.0 * np.log10(max(peak, 1e-9)), 2)
    rms_dbfs = round(20.0 * np.log10(max(rms, 1e-9)), 2)
    clipping = int(np.sum(np.abs(pcm) >= 0.999))

    # Windowed RMS (50ms) for noise floor & silence detection
    win = max(1, int(0.05 * sr))
    n_win = max(1, len(mono) // win)
    trimmed = mono[: n_win * win].reshape(n_win, win)
    win_rms = np.sqrt(np.mean(trimmed ** 2, axis=1))
    win_db = 20.0 * np.log10(np.maximum(win_rms, 1e-9))
    noise_floor = round(float(np.percentile(win_db, 10)), 2) if len(win_db) else -90.0

    silences: list[tuple[float, float]] = []
    in_sil = False
    s_start = 0.0
    for i, db in enumerate(win_db):
        t = i * 0.05
        if db < -45.0 and not in_sil:
            in_sil = True
            s_start = t
        elif db >= -45.0 and in_sil:
            in_sil = False
            if t - s_start >= 0.25:
                silences.append((round(s_start, 2), round(t, 2)))
    if in_sil:
        t_end = n_win * 0.05
        if t_end - s_start >= 0.25:
            silences.append((round(s_start, 2), round(t_end, 2)))

    # Spectral centroid on up to first 10s
    seg = mono[: min(len(mono), sr * 10)]
    if len(seg) >= 256:
        mag = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
        freqs = np.fft.rfftfreq(len(seg), 1.0 / sr)
        centroid = float(np.sum(freqs * mag) / max(1e-9, np.sum(mag)))
    else:
        centroid = 0.0

    stereo_bal = 0.0
    if channels >= 2:
        l_rms = float(np.sqrt(np.mean(pcm[:, 0] ** 2)))
        r_rms = float(np.sqrt(np.mean(pcm[:, 1] ** 2)))
        if l_rms + r_rms > 1e-9:
            stereo_bal = round((r_rms - l_rms) / (r_rms + l_rms), 3)

    lufs = measure_integrated_lufs(ap, runner=r)
    return AudioSignalReport(
        asset_id=aid,
        duration_seconds=duration,
        sample_rate=sr,
        channels=channels,
        peak_dbfs=peak_dbfs,
        rms_dbfs=rms_dbfs,
        integrated_lufs=lufs,
        dynamic_range_db=round(max(0.0, peak_dbfs - rms_dbfs), 2),
        clipping_samples=clipping,
        silence_intervals=silences,
        noise_floor_dbfs=noise_floor,
        spectral_centroid_hz=round(centroid, 1),
        stereo_balance=stereo_bal,
        provenance=AudioAnalysisProvenance(
            asset_id=aid,
            method="pcm_fft_ebur128_signal_analysis",
            backend="numpy_ffmpeg",
            is_ai_model=False,
        ),
    )
