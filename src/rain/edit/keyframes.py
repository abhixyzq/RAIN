"""Professional Keyframe Animation Engine with interpolation and FFmpeg expression export."""

from __future__ import annotations

from typing import Literal

from rain.timeline.models import Effect, Keyframe, RationalTime


def _interpolate_factor(u: float, mode: str) -> float:
    u = max(0.0, min(1.0, u))
    if mode == "step":
        return 0.0
    if mode == "ease_in":
        return u * u
    if mode == "ease_out":
        return 1.0 - (1.0 - u) * (1.0 - u)
    if mode in {"ease_in_out", "bezier"}:
        return u * u * (3.0 - 2.0 * u)
    return u  # linear


def add_keyframe(
    effect: Effect,
    parameter: str,
    time_sec: float,
    value: float,
    *,
    interpolation: Literal["linear", "step", "ease_in", "ease_out", "ease_in_out", "bezier"] = "linear",
    rate_num: int = 30,
    rate_den: int = 1,
) -> Keyframe:
    if time_sec < 0:
        raise ValueError("Keyframe time cannot be negative.")
    kf = Keyframe(
        parameter=parameter,
        time=RationalTime.from_seconds(time_sec, rate_num, rate_den),
        value=value,
        interpolation=interpolation,
    )
    effect.keyframes.append(kf)
    effect.keyframes.sort(key=lambda k: k.time.to_seconds())
    return kf


def remove_keyframe(effect: Effect, keyframe_id: str) -> bool:
    before = len(effect.keyframes)
    effect.keyframes = [k for k in effect.keyframes if k.id != keyframe_id]
    return len(effect.keyframes) < before


def update_keyframe(
    effect: Effect,
    keyframe_id: str,
    *,
    new_time_sec: float | None = None,
    new_value: float | None = None,
) -> Keyframe:
    for kf in effect.keyframes:
        if kf.id == keyframe_id:
            if new_time_sec is not None:
                if new_time_sec < 0:
                    raise ValueError("Keyframe time cannot be negative.")
                kf.time = RationalTime.from_seconds(new_time_sec, kf.time.rate_num, kf.time.rate_den)
            if new_value is not None:
                kf.value = new_value
            effect.keyframes.sort(key=lambda k: k.time.to_seconds())
            return kf
    raise KeyError(f"Keyframe '{keyframe_id}' not found.")


def evaluate_keyframes(
    keyframes: list[Keyframe],
    parameter: str,
    at_seconds: float,
    *,
    default_value: float = 1.0,
) -> float:
    """Evaluate an animated parameter at exact timestamp `at_seconds`."""
    pts = sorted((k for k in keyframes if k.parameter == parameter), key=lambda k: k.time.to_seconds())
    if not pts:
        return default_value
    if at_seconds <= pts[0].time.to_seconds():
        return pts[0].value
    if at_seconds >= pts[-1].time.to_seconds():
        return pts[-1].value

    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        ta, tb = a.time.to_seconds(), b.time.to_seconds()
        if ta <= at_seconds <= tb:
            span = max(1e-9, tb - ta)
            u = (at_seconds - ta) / span
            f = _interpolate_factor(u, a.interpolation)
            return round(a.value + (b.value - a.value) * f, 6)
    return pts[-1].value


def reverse_keyframes(effect: Effect, parameter: str, total_duration_seconds: float) -> None:
    """Mirror keyframes in time across [0, total_duration_seconds]."""
    for kf in effect.keyframes:
        if kf.parameter == parameter:
            mirrored = max(0.0, total_duration_seconds - kf.time.to_seconds())
            kf.time = RationalTime.from_seconds(mirrored, kf.time.rate_num, kf.time.rate_den)
    effect.keyframes.sort(key=lambda k: k.time.to_seconds())


def copy_keyframes(source: Effect, target: Effect, parameter: str) -> int:
    copied = [k.model_copy(deep=True) for k in source.keyframes if k.parameter == parameter]
    target.keyframes.extend(copied)
    target.keyframes.sort(key=lambda k: k.time.to_seconds())
    return len(copied)


def to_ffmpeg_piecewise_expr(keyframes: list[Keyframe], parameter: str, default_value: float = 1.0) -> str:
    """Build a safe, validated FFmpeg piecewise expression for animated parameters."""
    pts = sorted((k for k in keyframes if k.parameter == parameter), key=lambda k: k.time.to_seconds())
    if not pts:
        return f"{default_value:.4f}"
    if len(pts) == 1:
        return f"{pts[0].value:.4f}"

    expr = f"{pts[-1].value:.4f}"
    for i in range(len(pts) - 2, -1, -1):
        a, b = pts[i], pts[i + 1]
        ta, tb = a.time.to_seconds(), b.time.to_seconds()
        span = max(1e-4, tb - ta)
        va, vb = a.value, b.value
        if a.interpolation == "step":
            seg = f"{va:.4f}"
        else:
            seg = f"({va:.4f}+({vb - va:.4f})*((t-{ta:.4f})/{span:.4f}))"
        expr = f"if(between(t,{ta:.4f},{tb:.4f}),{seg},{expr})"
    return f"if(lt(t,{pts[0].time.to_seconds():.4f}),{pts[0].value:.4f},{expr})"
