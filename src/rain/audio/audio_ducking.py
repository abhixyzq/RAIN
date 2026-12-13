"""Intelligent Audio Ducking (Envelope & Sidechain-Style Gain Reduction during Speech)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from rain.audio.audio_analysis import load_pcm_mono_and_stereo
from rain.audio.sound_design import _write_wav
from rain.core.security import assert_not_source_media, validate_local_path
from rain.media.ffmpeg import FfmpegRunner


def apply_speech_ducking(
    music_path: Path | str,
    speech_path: Path | str,
    output_path: Path | str,
    *,
    duck_db: float = -10.0,
    threshold_db: float = -32.0,
    attack_sec: float = 0.08,
    release_sec: float = 0.30,
    runner: FfmpegRunner | None = None,
) -> dict[str, object]:
    """Duck music gain smoothly whenever speech activity exceeds threshold_db, and mix."""
    m_p = validate_local_path(music_path, must_exist=True)
    s_p = validate_local_path(speech_path, must_exist=True)
    out_p = validate_local_path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    assert_not_source_media(out_p, [m_p, s_p])

    r = runner or FfmpegRunner()
    m_pcm, sr = load_pcm_mono_and_stereo(m_p, sample_rate=48000, runner=r)
    s_pcm, _ = load_pcm_mono_and_stereo(s_p, sample_rate=48000, runner=r)

    m_mono = m_pcm.mean(axis=1)
    s_mono = s_pcm.mean(axis=1)
    n = max(len(m_mono), len(s_mono))
    if len(m_mono) < n:
        m_mono = np.pad(m_mono, (0, n - len(m_mono)))
    if len(s_mono) < n:
        s_mono = np.pad(s_mono, (0, n - len(s_mono)))

    # Compute 20ms speech RMS envelope
    win = int(0.02 * sr)
    thresh_lin = 10.0 ** (threshold_db / 20.0)
    min_gain = 10.0 ** (duck_db / 20.0)

    gain_curve = np.ones(n, dtype=np.float32)
    cur_gain = 1.0
    att_step = (1.0 - min_gain) / max(1.0, attack_sec / 0.02)
    rel_step = (1.0 - min_gain) / max(1.0, release_sec / 0.02)

    active_frames = 0
    total_frames = max(1, n // win)
    for fi in range(total_frames):
        st = fi * win
        ed = min(n, st + win)
        rms = float(np.sqrt(np.mean(s_mono[st:ed] ** 2)))
        if rms > thresh_lin:
            cur_gain = max(min_gain, cur_gain - att_step)
            active_frames += 1
        else:
            cur_gain = min(1.0, cur_gain + rel_step)
        gain_curve[st:ed] = cur_gain

    ducked_music = m_mono * gain_curve
    mixed = np.clip(ducked_music + s_mono, -0.98, 0.98)
    _write_wav(out_p, mixed, sample_rate=sr)

    return {
        "output_path": str(out_p),
        "speech_active_ratio": round(active_frames / float(total_frames), 3),
        "min_applied_gain_db": round(20.0 * float(np.log10(max(float(np.min(gain_curve)), 1e-6))), 2),
        "mean_applied_gain_db": round(20.0 * float(np.log10(max(float(np.mean(gain_curve)), 1e-6))), 2),
    }
