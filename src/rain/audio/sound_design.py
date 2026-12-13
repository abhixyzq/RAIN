"""Deterministic Procedural Sound & SFX Synthesis (Not claimed as generative AI music)."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from rain.core.security import validate_local_path


def _write_wav(path: Path, samples: np.ndarray, sample_rate: int = 48000) -> Path:
    out = validate_local_path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(samples, -0.99, 0.99)
    pcm16 = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(1 if pcm16.ndim == 1 else pcm16.shape[1])
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())
    return out


def synthesize_procedural_sfx(
    kind: str,
    output_path: Path | str,
    *,
    duration_sec: float = 1.0,
    sample_rate: int = 48000,
) -> Path:
    """Synthesize clean mathematical SFX (`whoosh`, `riser`, `impact`, `tone`, `ambient_pad`, `ui_click`)."""
    n = max(1, int(round(duration_sec * sample_rate)))
    t = np.linspace(0.0, duration_sec, n, endpoint=False)
    rng = np.random.default_rng(42)

    if kind == "whoosh":
        noise = rng.normal(0.0, 0.35, n)
        env = np.sin(np.pi * t / max(1e-4, duration_sec)) ** 2
        sig = noise * env
    elif kind == "riser":
        freq = 120.0 + 680.0 * (t / max(1e-4, duration_sec)) ** 1.6
        phase = 2.0 * np.pi * np.cumsum(freq) / sample_rate
        env = np.linspace(0.05, 0.6, n)
        sig = np.sin(phase) * env
    elif kind == "impact":
        freq = 140.0 * np.exp(-5.0 * t) + 38.0
        phase = 2.0 * np.pi * np.cumsum(freq) / sample_rate
        env = np.exp(-6.0 * t)
        sig = 0.75 * np.sin(phase) * env
    elif kind == "ambient_pad":
        sig = 0.18 * (np.sin(2 * np.pi * 220 * t) + 0.6 * np.sin(2 * np.pi * 330 * t) + 0.4 * np.sin(2 * np.pi * 440 * t))
        fade = np.minimum(1.0, np.minimum(t / 0.25, (duration_sec - t) / 0.25))
        sig *= np.clip(fade, 0.0, 1.0)
    elif kind == "ui_click":
        env = np.exp(-35.0 * t)
        sig = 0.5 * np.sin(2 * np.pi * 1200 * t) * env
    else:  # tone / rhythmic pulse
        sig = 0.35 * np.sin(2 * np.pi * 440.0 * t)

    return _write_wav(Path(output_path), sig, sample_rate=sample_rate)
