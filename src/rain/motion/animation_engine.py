"""Animation Evaluation, Loop/Ping-Pong, Stagger, and Parent-Child Cycle Validation."""

from __future__ import annotations

from rain.motion.easing import evaluate_easing
from rain.motion.schemas import AnimationCurve, MotionComposition, MotionLayer


def validate_layer_hierarchy(layers: list[MotionLayer]) -> list[str]:
    """Detect invalid parent references and circular parent-child cycles."""
    by_id = {l.layer_id: l for l in layers}
    errors: list[str] = []
    for l in layers:
        if l.parent_id is not None and l.parent_id not in by_id:
            errors.append(f"Layer '{l.name}' references missing parent '{l.parent_id}'.")
            continue
        seen: set[str] = {l.layer_id}
        cur = l.parent_id
        while cur is not None:
            if cur in seen:
                errors.append(f"Circular parent hierarchy detected involving layer '{l.name}'.")
                break
            seen.add(cur)
            cur = by_id[cur].parent_id if cur in by_id else None
    return errors


def evaluate_curve(curve: AnimationCurve, time_sec: float, default_val: float) -> float:
    """Evaluate an AnimationCurve at `time_sec` with offset, reverse, and loop/ping-pong."""
    kfs = sorted(curve.keyframes, key=lambda k: k.time_sec)
    if not kfs:
        return default_val

    t = time_sec - curve.time_offset_sec
    span = kfs[-1].time_sec - kfs[0].time_sec
    if span > 0:
        if curve.loop_mode == "loop":
            t = kfs[0].time_sec + ((t - kfs[0].time_sec) % span)
        elif curve.loop_mode == "ping_pong":
            cycle = (t - kfs[0].time_sec) % (2.0 * span)
            t = kfs[0].time_sec + (cycle if cycle <= span else 2.0 * span - cycle)
    if curve.reversed:
        t = kfs[-1].time_sec - (t - kfs[0].time_sec)

    if t <= kfs[0].time_sec:
        return kfs[0].value
    if t >= kfs[-1].time_sec:
        return kfs[-1].value

    for i in range(len(kfs) - 1):
        a, b = kfs[i], kfs[i + 1]
        if a.time_sec <= t <= b.time_sec:
            dt = b.time_sec - a.time_sec
            u = (t - a.time_sec) / dt if dt > 0 else 0.0
            e = evaluate_easing(u, b.easing)
            return a.value + (b.value - a.value) * e
    return kfs[-1].value


def resolve_layer_world_transform(
    layer: MotionLayer,
    by_id: dict[str, MotionLayer],
    time_sec: float,
    *,
    _depth: int = 0,
) -> dict[str, float]:
    """Compute world position, scale, rotation, and opacity including parent hierarchy."""
    if _depth > 16:
        raise ValueError("Parent hierarchy depth exceeded.")
    vals = {
        "x": layer.x,
        "y": layer.y,
        "scale_x": layer.scale_x,
        "scale_y": layer.scale_y,
        "rotation_deg": layer.rotation_deg,
        "opacity": layer.opacity,
    }
    for c in layer.curves:
        if c.property_name in vals:
            vals[c.property_name] = evaluate_curve(c, time_sec, vals[c.property_name])
    if layer.parent_id and layer.parent_id in by_id:
        p = resolve_layer_world_transform(by_id[layer.parent_id], by_id, time_sec, _depth=_depth + 1)
        vals["x"] += p["x"]
        vals["y"] += p["y"]
        vals["scale_x"] *= p["scale_x"]
        vals["scale_y"] *= p["scale_y"]
        vals["rotation_deg"] += p["rotation_deg"]
        vals["opacity"] *= p["opacity"]
    return vals
