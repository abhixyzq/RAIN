"""Deterministic Easing Functions (Linear, Step, Ease, Bezier, Bounce, Elastic, Overshoot, Spring)."""

from __future__ import annotations

import math


def evaluate_easing(u: float, mode: str) -> float:
    """Evaluate normalized progress u in [0, 1] for any supported easing curve."""
    u = max(0.0, min(1.0, u))
    if mode == "step":
        return 0.0 if u < 1.0 else 1.0
    if mode == "ease_in":
        return u * u * u
    if mode == "ease_out":
        return 1.0 - (1.0 - u) ** 3
    if mode in {"ease_in_out", "bezier"}:
        return u * u * (3.0 - 2.0 * u)
    if mode == "overshoot":
        s = 1.70158
        t = u - 1.0
        return t * t * ((s + 1.0) * t + s) + 1.0
    if mode == "elastic":
        if u in (0.0, 1.0):
            return u
        return (2.0 ** (-10.0 * u)) * math.sin((u * 10.0 - 0.75) * (2.0 * math.pi / 3.0)) + 1.0
    if mode == "bounce":
        n1, d1 = 7.5625, 2.75
        if u < 1.0 / d1:
            return n1 * u * u
        if u < 2.0 / d1:
            t = u - 1.5 / d1
            return n1 * t * t + 0.75
        if u < 2.5 / d1:
            t = u - 2.25 / d1
            return n1 * t * t + 0.9375
        t = u - 2.625 / d1
        return n1 * t * t + 0.984375
    if mode == "spring":
        return 1.0 - math.exp(-6.0 * u) * math.cos(12.0 * u)
    return u  # linear
