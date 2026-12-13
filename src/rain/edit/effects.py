"""Extensible Executable Effect Registry and Lifecycle Management (Phase 06)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from rain.timeline.models import Clip, Effect


class EffectParameterSpec(BaseModel):
    """Typed parameter constraint for an executable effect."""

    name: str
    param_type: Literal["float", "int", "bool", "str", "path"]
    default: Any
    min_value: float | None = None
    max_value: float | None = None
    choices: list[str] | None = None
    description: str = ""


class EffectDefinition(BaseModel):
    """Full metadata and capability contract for a RAIN effect."""

    effect_id: str
    version: str = "1.0.0"
    description: str
    category: Literal["fade", "color", "transform", "time", "stabilization", "compositing", "text", "audio"]
    supported_media_types: list[Literal["video", "audio", "image", "graphics"]] = Field(default_factory=lambda: ["video"])
    parameters: list[EffectParameterSpec] = Field(default_factory=list)
    keyframeable: bool = False
    backends: list[str] = Field(default_factory=lambda: ["ffmpeg"])
    resource_requirements: str = "low_cpu"
    capability_status: Literal["VERIFIED", "PARTIAL", "UNVERIFIED", "BLOCKED"] = "VERIFIED"
    license: str = "GPL-3.0 (FFmpeg subprocess)"


class EffectRegistry:
    """Registry managing effect definitions, validation, and clip stack lifecycle."""

    def __init__(self) -> None:
        self._defs: dict[str, EffectDefinition] = {}

    def register(self, definition: EffectDefinition) -> None:
        self._defs[definition.effect_id] = definition

    def get(self, effect_id: str) -> EffectDefinition | None:
        return self._defs.get(effect_id)

    def list_effects(self) -> list[EffectDefinition]:
        return [self._defs[k] for k in sorted(self._defs.keys())]

    def validate_effect(self, effect: Effect) -> list[str]:
        defn = self.get(effect.effect_type)
        if defn is None:
            return [f"Unknown or unregistered effect '{effect.effect_type}'."]
        errors: list[str] = []
        spec_map = {p.name: p for p in defn.parameters}
        for k, v in effect.parameters.items():
            if k not in spec_map:
                continue
            spec = spec_map[k]
            if spec.param_type in {"float", "int"}:
                try:
                    num = float(v)
                except (TypeError, ValueError):
                    errors.append(f"Effect '{effect.effect_type}' param '{k}' must be numeric.")
                    continue
                if spec.min_value is not None and num < spec.min_value:
                    errors.append(f"Effect '{effect.effect_type}' param '{k}'={num} < min {spec.min_value}.")
                if spec.max_value is not None and num > spec.max_value:
                    errors.append(f"Effect '{effect.effect_type}' param '{k}'={num} > max {spec.max_value}.")
            if spec.choices and str(v) not in spec.choices:
                errors.append(f"Effect '{effect.effect_type}' param '{k}'='{v}' not in {spec.choices}.")
        return errors

    @staticmethod
    def configure_on_clip(clip: Clip, effect_type: str, parameters: dict[str, Any], *, order: int | None = None) -> Effect:
        eff = Effect(
            effect_type=effect_type,
            parameters=parameters,
            order=order if order is not None else len(clip.effects),
            enabled=True,
        )
        clip.effects.append(eff)
        return eff

    @staticmethod
    def set_enabled(clip: Clip, effect_id: str, enabled: bool) -> bool:
        for eff in clip.effects:
            if eff.id == effect_id:
                eff.enabled = enabled
                return True
        return False

    @staticmethod
    def reorder_stack(clip: Clip, ordered_ids: list[str]) -> None:
        by_id = {e.id: e for e in clip.effects}
        if set(ordered_ids) != set(by_id.keys()):
            raise ValueError("ordered_ids must match exact set of effect IDs on clip.")
        clip.effects = [by_id[eid] for eid in ordered_ids]
        for idx, eff in enumerate(clip.effects):
            eff.order = idx

    @staticmethod
    def serialize_stack(clip: Clip) -> list[dict[str, Any]]:
        return [e.model_dump(mode="json") for e in sorted(clip.effects, key=lambda x: x.order)]

    @staticmethod
    def restore_stack(clip: Clip, data: list[dict[str, Any]]) -> None:
        clip.effects = [Effect.model_validate(item) for item in data]


def build_default_effect_registry() -> EffectRegistry:
    """Create the default RAIN Phase 06 EffectRegistry backed by verified FFmpeg filters."""
    reg = EffectRegistry()
    defs = [
        EffectDefinition(
            effect_id="fade_in",
            description="Video & audio fade-in from black/silence.",
            category="fade",
            supported_media_types=["video", "audio"],
            parameters=[EffectParameterSpec(name="duration", param_type="float", default=0.5, min_value=0.05, max_value=10.0)],
        ),
        EffectDefinition(
            effect_id="fade_out",
            description="Video & audio fade-out to black/silence.",
            category="fade",
            supported_media_types=["video", "audio"],
            parameters=[EffectParameterSpec(name="duration", param_type="float", default=0.5, min_value=0.05, max_value=10.0)],
        ),
        EffectDefinition(
            effect_id="color_correction",
            description="Primary color correction (exposure, brightness, contrast, saturation, gamma, temperature, tint, hue).",
            category="color",
            parameters=[
                EffectParameterSpec(name="exposure", param_type="float", default=0.0, min_value=-2.0, max_value=2.0),
                EffectParameterSpec(name="brightness", param_type="float", default=0.0, min_value=-1.0, max_value=1.0),
                EffectParameterSpec(name="contrast", param_type="float", default=1.0, min_value=0.0, max_value=3.0),
                EffectParameterSpec(name="saturation", param_type="float", default=1.0, min_value=0.0, max_value=3.0),
                EffectParameterSpec(name="gamma", param_type="float", default=1.0, min_value=0.1, max_value=5.0),
                EffectParameterSpec(name="temperature", param_type="float", default=0.0, min_value=-1.0, max_value=1.0),
                EffectParameterSpec(name="tint", param_type="float", default=0.0, min_value=-1.0, max_value=1.0),
                EffectParameterSpec(name="hue_deg", param_type="float", default=0.0, min_value=-180.0, max_value=180.0),
            ],
        ),
        EffectDefinition(
            effect_id="color_grade",
            description="Shadow/midtone/highlight color balance and creative look intensity.",
            category="color",
            parameters=[
                EffectParameterSpec(name="shadows_warmth", param_type="float", default=0.0, min_value=-1.0, max_value=1.0),
                EffectParameterSpec(name="highlights_warmth", param_type="float", default=0.0, min_value=-1.0, max_value=1.0),
                EffectParameterSpec(name="midtones_contrast", param_type="float", default=1.0, min_value=0.5, max_value=2.0),
                EffectParameterSpec(name="intensity", param_type="float", default=1.0, min_value=0.0, max_value=1.0),
            ],
        ),
        EffectDefinition(
            effect_id="lut_3d",
            description="Validated 3D .cube LUT application via FFmpeg lut3d.",
            category="color",
            parameters=[
                EffectParameterSpec(name="lut_path", param_type="path", default=""),
                EffectParameterSpec(name="intensity", param_type="float", default=1.0, min_value=0.0, max_value=1.0),
            ],
        ),
        EffectDefinition(
            effect_id="keyframed_zoom",
            description="Animated zoom/scale transform evaluated from keyframes.",
            category="transform",
            keyframeable=True,
            parameters=[
                EffectParameterSpec(name="start_scale", param_type="float", default=1.0, min_value=0.5, max_value=3.0),
                EffectParameterSpec(name="end_scale", param_type="float", default=1.15, min_value=0.5, max_value=3.0),
            ],
        ),
        EffectDefinition(
            effect_id="keyframed_opacity",
            description="Animated clip opacity evaluated from keyframes.",
            category="compositing",
            keyframeable=True,
            parameters=[EffectParameterSpec(name="opacity", param_type="float", default=1.0, min_value=0.0, max_value=1.0)],
        ),
        EffectDefinition(
            effect_id="stabilize",
            description="2-pass FFmpeg VidStab camera stabilization.",
            category="stabilization",
            resource_requirements="medium_cpu",
            parameters=[
                EffectParameterSpec(name="shakiness", param_type="int", default=5, min_value=1, max_value=10),
                EffectParameterSpec(name="smoothing", param_type="int", default=10, min_value=1, max_value=60),
                EffectParameterSpec(name="zoom", param_type="float", default=0.0, min_value=0.0, max_value=20.0),
            ],
        ),
        EffectDefinition(
            effect_id="freeze_frame",
            description="Freeze last/target frame for a specified duration.",
            category="time",
            parameters=[EffectParameterSpec(name="duration", param_type="float", default=1.0, min_value=0.1, max_value=30.0)],
        ),
        EffectDefinition(
            effect_id="text_overlay",
            description="Static or keyframed English/Hindi Unicode text overlay via FFmpeg drawtext.",
            category="text",
            supported_media_types=["video", "graphics"],
            keyframeable=True,
            parameters=[
                EffectParameterSpec(name="text", param_type="str", default=""),
                EffectParameterSpec(name="font_size", param_type="int", default=42, min_value=12, max_value=200),
                EffectParameterSpec(name="color", param_type="str", default="white"),
                EffectParameterSpec(name="position", param_type="str", default="bottom_center"),
                EffectParameterSpec(name="box", param_type="bool", default=True),
            ],
        ),
        EffectDefinition(
            effect_id="audio_loudnorm",
            description="EBU R128 loudness normalization.",
            category="audio",
            supported_media_types=["audio", "video"],
            parameters=[EffectParameterSpec(name="target_lufs", param_type="float", default=-16.0, min_value=-30.0, max_value=-5.0)],
        ),
        EffectDefinition(
            effect_id="audio_pan",
            description="Stereo audio panning (-1.0 left to +1.0 right).",
            category="audio",
            supported_media_types=["audio", "video"],
            parameters=[EffectParameterSpec(name="pan", param_type="float", default=0.0, min_value=-1.0, max_value=1.0)],
        ),
    ]
    for d in defs:
        reg.register(d)
    return reg
