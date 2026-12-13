"""Unit tests for Phase 09 Motion Graphics & VFX (schemas, easing, expressions, Hindi clusters, SVG, DAG)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from rain.audio.schemas import BeatEvent
from rain.motion.animation_engine import evaluate_curve, resolve_layer_world_transform, validate_layer_hierarchy
from rain.motion.audio_reactive import compute_beat_pulse
from rain.motion.easing import evaluate_easing
from rain.motion.motion_cache import MotionCache
from rain.motion.motion_render import apply_motion_revision
from rain.motion.procedural_animation import evaluate_safe_expression
from rain.motion.schemas import (
    AnimationCurve,
    GraphicsStyle,
    ImageLayer,
    MotionComposition,
    MotionEffect,
    MotionKeyframe,
    MotionLayer,
    ParticleEmitter,
    ShapeLayer,
    TextLayer,
)
from rain.motion.typography import split_grapheme_clusters
from rain.motion.vector_shapes import export_shape_svg, sanitize_svg_content
from rain.vfx.blender_backend import get_blender_status
from rain.vfx.node_graph import execute_vfx_graph, validate_vfx_graph
from rain.vfx.schemas import VFXConnection, VFXGraph, VFXNode


def test_easing_hierarchy_and_safe_procedural_expressions() -> None:
    for mode in ("linear", "step", "ease_in", "ease_out", "ease_in_out", "bezier", "bounce", "elastic", "overshoot", "spring"):
        val = evaluate_easing(0.5, mode)
        assert isinstance(val, float)

    curve = AnimationCurve(
        property_name="x",
        keyframes=[MotionKeyframe(time_sec=0.0, value=100.0), MotionKeyframe(time_sec=1.0, value=200.0)],
        loop_mode="ping_pong",
    )
    assert evaluate_curve(curve, 1.5, 0.0) == pytest.approx(150.0, abs=5.0)

    p = MotionLayer(layer_id="p", name="Parent", x=100.0, y=50.0)
    c = MotionLayer(layer_id="c", name="Child", parent_id="p", x=20.0, y=10.0)
    assert not validate_layer_hierarchy([p, c])
    w = resolve_layer_world_transform(c, {"p": p, "c": c}, 0.0)
    assert w["x"] == 120.0 and w["y"] == 60.0

    # Cycle detection
    p.parent_id = "c"
    assert validate_layer_hierarchy([p, c])

    # Safe expression vs arbitrary Python injection
    assert evaluate_safe_expression("540 + 40 * sin(0)", t=0.0) == pytest.approx(540.0)
    with pytest.raises(ValueError):
        evaluate_safe_expression("__import__('os').system('calc')", t=0.0)


def test_hindi_grapheme_clusters_svg_security_and_audio_reactive(tmp_path: Path) -> None:
    clusters = split_grapheme_clusters("प्रगति")
    assert clusters[0] == "प्र"  # Virama conjunct preserved intact
    assert len(clusters) == 3

    shape = ShapeLayer(name="Box", shape_type="rounded_rect", width=200, height=80, style=GraphicsStyle(corner_radius=12))
    svg_p = export_shape_svg(shape, tmp_path / "box.svg")
    assert svg_p.is_file()
    with pytest.raises(ValueError):
        sanitize_svg_content('<svg><script>alert(1)</script></svg>')
    with pytest.raises(ValueError):
        sanitize_svg_content('<svg><image href="https://evil.example/x.png"/></svg>')

    pulse = compute_beat_pulse(1.02, [BeatEvent(timestamp_sec=1.0, strength=0.9)])
    assert pulse > 0.7


def test_vfx_graph_blender_cache_and_locked_revisions(tmp_path: Path) -> None:
    n_in = VFXNode(node_id="in", node_type="MediaInput")
    n_gl = VFXNode(node_id="gl", node_type="Glow", parameters={"intensity": 0.6})
    n_vg = VFXNode(node_id="vg", node_type="Vignette", parameters={"intensity": 0.5})
    n_out = VFXNode(node_id="out", node_type="Output")
    g = VFXGraph(
        name="TestGraph",
        nodes=[n_in, n_gl, n_vg, n_out],
        connections=[
            VFXConnection(source_node_id="in", target_node_id="gl"),
            VFXConnection(source_node_id="gl", target_node_id="vg"),
            VFXConnection(source_node_id="vg", target_node_id="out"),
        ],
    )
    assert not validate_vfx_graph(g)
    img = np.full((64, 64, 3), 100, dtype=np.uint8)
    out = execute_vfx_graph(g, img)
    assert out.shape == img.shape

    g.connections.append(VFXConnection(source_node_id="vg", target_node_id="gl"))
    assert validate_vfx_graph(g)

    bl = get_blender_status()
    assert bl["status"] in {"VERIFIED", "BLOCKED"}

    # Revision with locked layer protection
    t_open = TextLayer(name="Title", text="RAIN", effects=[MotionEffect(effect_type="glow", intensity=1.0)])
    t_locked = TextLayer(name="Locked", text="Keep", locked=True)
    pe = ParticleEmitter(name="Dust")
    logo = ImageLayer(name="Logo", image_path="logo.png", y=800.0)
    comp = MotionComposition(name="Rev", layers=[t_open, t_locked, pe, logo])
    changes = apply_motion_revision(comp, "Change title color to warm gold, reduce glow, remove particles, move logo upward")
    assert len(changes) >= 4
    assert t_locked.style.color_rgba == (255, 255, 255, 255)
    assert pe.visible is False and logo.y == 680.0

    mc = MotionCache(tmp_path / "mcache.db")
    dummy = tmp_path / "out.mp4"
    dummy.write_bytes(b"123")
    mc.put(project_id="p1", comp_id="c1", spec_hash="abc", output_path=str(dummy), meta={"fps": 30})
    assert mc.get(project_id="p1", comp_id="c1", spec_hash="abc") is not None
    assert mc.get(project_id="p2", comp_id="c1", spec_hash="abc") is None
