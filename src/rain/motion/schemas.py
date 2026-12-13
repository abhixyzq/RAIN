"""Versioned Pydantic v2 schemas for RAIN Motion Graphics (Phase 09)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field


class MotionKeyframe(BaseModel):
    """Keyframe for a motion layer property."""

    time_sec: float = Field(ge=0.0)
    value: float
    easing: Literal[
        "linear",
        "step",
        "ease_in",
        "ease_out",
        "ease_in_out",
        "bezier",
        "bounce",
        "elastic",
        "overshoot",
        "spring",
    ] = "ease_in_out"


class AnimationCurve(BaseModel):
    """Animated property curve with loop/ping-pong/reverse/offset controls."""

    property_name: str
    keyframes: list[MotionKeyframe] = Field(default_factory=list)
    loop_mode: Literal["none", "loop", "ping_pong"] = "none"
    time_offset_sec: float = 0.0
    reversed: bool = False


class AnimationExpression(BaseModel):
    """Safe, AST-whitelisted mathematical animation expression (no Python eval/exec)."""

    property_name: str
    expression: str  # e.g. "540 + 40 * sin(2 * pi * t)"
    seed: int = 42


class TypographyStyle(BaseModel):
    """Typography styling for English, Hindi, and Hinglish text layers."""

    font_family: str | None = None
    font_size: int = Field(default=64, ge=8, le=400)
    color_rgba: tuple[int, int, int, int] = (255, 255, 255, 255)
    outline_color_rgba: tuple[int, int, int, int] = (0, 0, 0, 220)
    outline_width: int = Field(default=0, ge=0, le=20)
    shadow_offset: tuple[int, int] = (0, 0)
    box_bg_rgba: tuple[int, int, int, int] | None = None
    align: Literal["left", "center", "right"] = "center"
    line_spacing: float = 1.2


class GraphicsStyle(BaseModel):
    """Vector shape styling."""

    fill_rgba: tuple[int, int, int, int] = (240, 195, 65, 255)
    stroke_rgba: tuple[int, int, int, int] = (255, 255, 255, 255)
    stroke_width: int = Field(default=0, ge=0, le=50)
    corner_radius: int = Field(default=0, ge=0, le=200)


class MotionPath(BaseModel):
    """2D waypoint path for path-following or trim-path animations."""

    points: list[tuple[float, float]] = Field(default_factory=list)
    closed: bool = False


class MotionEffect(BaseModel):
    """Effect attached to a motion layer."""

    effect_type: Literal["glow", "gaussian_blur", "vignette", "film_grain", "chromatic_aberration", "pixelate"]
    intensity: float = Field(default=0.5, ge=0.0, le=2.0)
    enabled: bool = True


class MotionLayer(BaseModel):
    """Base motion composition layer."""

    layer_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:10])
    name: str
    layer_kind: Literal["text", "shape", "image", "video", "camera", "particles", "chart"] = "shape"
    parent_id: str | None = None
    order: int = 0
    visible: bool = True
    locked: bool = False
    start_sec: float = Field(default=0.0, ge=0.0)
    end_sec: float | None = None
    x: float = 960.0
    y: float = 540.0
    anchor_x: float = 0.0
    anchor_y: float = 0.0
    scale_x: float = Field(default=1.0, gt=0.0)
    scale_y: float = Field(default=1.0, gt=0.0)
    rotation_deg: float = 0.0
    opacity: float = Field(default=1.0, ge=0.0, le=1.0)
    blend_mode: Literal["normal", "add", "multiply", "screen"] = "normal"
    curves: list[AnimationCurve] = Field(default_factory=list)
    expressions: list[AnimationExpression] = Field(default_factory=list)
    effects: list[MotionEffect] = Field(default_factory=list)
    mask_polygon: list[tuple[float, float]] | None = None
    z_depth: float = 0.0


class TextLayer(MotionLayer):
    """Kinetic typography / title / lower-third layer."""

    layer_kind: Literal["text"] = "text"
    text: str
    style: TypographyStyle = Field(default_factory=TypographyStyle)
    kinetic_mode: Literal["none", "fade", "slide_up", "scale_pop", "typewriter", "word_by_word"] = "fade"
    kinetic_duration_sec: float = Field(default=1.2, gt=0.0)


class ShapeLayer(MotionLayer):
    """Programmable vector shape / progress bar / path layer."""

    layer_kind: Literal["shape"] = "shape"
    shape_type: Literal["rect", "rounded_rect", "circle", "ellipse", "line", "polygon", "progress_bar"] = "rect"
    width: float = Field(default=300.0, gt=0.0)
    height: float = Field(default=120.0, gt=0.0)
    points: list[tuple[float, float]] = Field(default_factory=list)
    progress: float = Field(default=1.0, ge=0.0, le=1.0)
    style: GraphicsStyle = Field(default_factory=GraphicsStyle)


class ImageLayer(MotionLayer):
    """Approved brand logo or image layer."""

    layer_kind: Literal["image"] = "image"
    image_path: str
    target_width: int = Field(default=240, gt=0)
    target_height: int = Field(default=240, gt=0)


class VideoLayer(MotionLayer):
    """Video background or footage layer."""

    layer_kind: Literal["video"] = "video"
    video_path: str


class CameraLayer(MotionLayer):
    """2.5D parallax camera layer (not claimed as 3D reconstruction)."""

    layer_kind: Literal["camera"] = "camera"
    zoom: float = Field(default=1.0, gt=0.1)


class ParticleEmitter(MotionLayer):
    """Bounded deterministic procedural particle emitter."""

    layer_kind: Literal["particles"] = "particles"
    particle_style: Literal["dust", "sparks", "confetti", "light_orbs"] = "dust"
    max_particles: int = Field(default=48, ge=1, le=500)
    gravity: float = 12.0
    drag: float = 0.98
    seed: int = 42
    color_rgba: tuple[int, int, int, int] = (255, 220, 140, 180)


class MotionPreset(BaseModel):
    """Parameterized reusable composition preset."""

    preset_id: str
    name: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class MotionComposition(BaseModel):
    """Editable layered motion graphics composition."""

    comp_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    name: str
    width: int = Field(default=1920, gt=0)
    height: int = Field(default=1080, gt=0)
    fps: float = Field(default=30.0, gt=0.0)
    duration_seconds: float = Field(default=5.0, gt=0.0)
    transparent_bg: bool = True
    background_rgba: tuple[int, int, int, int] = (12, 16, 24, 255)
    layers: list[TextLayer | ShapeLayer | ImageLayer | VideoLayer | CameraLayer | ParticleEmitter | MotionLayer] = Field(
        default_factory=list
    )


class RenderSpecification(BaseModel):
    """Output specification for rendering a MotionComposition."""

    output_path: str
    format: Literal["mp4", "mov_alpha", "png_sequence"] = "mp4"
    use_qsv: bool = True


class MotionRenderResult(BaseModel):
    """Verified motion render output metrics."""

    output_path: str
    width: int
    height: int
    fps: float
    duration_seconds: float
    frames_rendered: int
    render_time_seconds: float
    has_alpha: bool
    cache_hit: bool = False
