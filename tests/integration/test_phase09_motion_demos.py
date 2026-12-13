"""Integration tests for Phase 09 Real Motion Rendering (MP4, Hindi Kinetic Title, Alpha MOV, Revisions)."""

from __future__ import annotations

from pathlib import Path

from rain.audio.schemas import BeatEvent
from rain.media.scanner import inspect_media_file
from rain.motion.motion_render import apply_motion_revision, render_motion_composition
from rain.motion.schemas import (
    AnimationExpression,
    GraphicsStyle,
    MotionComposition,
    MotionEffect,
    ParticleEmitter,
    RenderSpecification,
    ShapeLayer,
    TextLayer,
    TypographyStyle,
)


def test_phase09_kinetic_hindi_alpha_and_revision_renders(tmp_path: Path) -> None:
    comp = MotionComposition(
        name="Phase 09 Demo",
        width=640,
        height=360,
        fps=15.0,
        duration_seconds=2.0,
        transparent_bg=False,
        layers=[
            ParticleEmitter(name="Dust", particle_style="dust", max_particles=24, order=0),
            ShapeLayer(
                name="AudioReactiveBar",
                shape_type="progress_bar",
                x=320,
                y=290,
                width=400,
                height=18,
                progress=0.75,
                style=GraphicsStyle(fill_rgba=(240, 195, 65, 255)),
                order=1,
            ),
            TextLayer(
                name="HindiTitle",
                text="RAIN प्रगति",
                x=320,
                y=160,
                kinetic_mode="typewriter",
                kinetic_duration_sec=1.2,
                style=TypographyStyle(font_size=48, outline_width=2),
                expressions=[AnimationExpression(property_name="y", expression="160 + 8 * sin(2 * pi * t)")],
                effects=[MotionEffect(effect_type="glow", intensity=0.8)],
                order=2,
            ),
        ],
    )
    beats = [BeatEvent(timestamp_sec=0.5, strength=0.9), BeatEvent(timestamp_sec=1.5, strength=0.9)]
    res_mp4 = render_motion_composition(
        comp,
        RenderSpecification(output_path=str(tmp_path / "motion.mp4"), format="mp4", use_qsv=True),
        beats=beats,
    )
    assert Path(res_mp4.output_path).is_file() and res_mp4.frames_rendered == 30
    assert inspect_media_file(res_mp4.output_path).status == "valid"

    # Transparent RGBA MOV
    comp.transparent_bg = True
    res_mov = render_motion_composition(
        comp,
        RenderSpecification(output_path=str(tmp_path / "overlay.mov"), format="mov_alpha", use_qsv=False),
    )
    assert Path(res_mov.output_path).is_file() and res_mov.has_alpha is True

    # Revision
    changes = apply_motion_revision(comp, "Change title color to warm gold and remove particles")
    assert len(changes) >= 2
    res_rev = render_motion_composition(
        comp,
        RenderSpecification(output_path=str(tmp_path / "motion_rev.mp4"), format="mp4", use_qsv=True),
    )
    assert Path(res_rev.output_path).is_file()
