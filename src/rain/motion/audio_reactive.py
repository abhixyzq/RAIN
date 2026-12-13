"""Audio-Reactive Motion Graphics Driven by Phase 08 Measured BeatEvents."""

from __future__ import annotations

import math

from rain.audio.schemas import BeatEvent


def compute_beat_pulse(time_sec: float, beats: list[BeatEvent], *, decay_sec: float = 0.22) -> float:
    """Return a [0.0, 1.0] pulse envelope peaking at each measured BeatEvent timestamp."""
    if not beats:
        return 0.0
    best = 0.0
    for b in beats:
        dt = time_sec - b.timestamp_sec
        if 0.0 <= dt <= decay_sec:
            val = b.strength * math.exp(-dt / max(0.03, decay_sec * 0.45))
            if val > best:
                best = val
    return min(1.0, best)
