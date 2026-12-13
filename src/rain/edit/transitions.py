"""Professional Transition Engine (FFmpeg xfade & acrossfade with handle validation)."""

from __future__ import annotations

from pydantic import BaseModel

from rain.timeline.models import Clip, Transition

# Maps RAIN transition names to verified FFmpeg `xfade` transition identifiers
XFADE_TRANSITION_MAP: dict[str, str] = {
    "crossfade": "fade",
    "cross_dissolve": "fade",
    "dip_to_black": "fadeblack",
    "fade_to_black": "fadeblack",
    "dip_to_white": "fadewhite",
    "wipe": "wipeleft",
    "wipe_left": "wipeleft",
    "wipe_right": "wiperight",
    "wipe_up": "wipeup",
    "wipe_down": "wipedown",
    "slide_left": "slideleft",
    "slide_right": "slideright",
    "zoom": "zoomin",
    "radial": "radial",
    "circle_open": "circleopen",
}


class TransitionSpec(BaseModel):
    """Metadata for a supported executable transition."""

    name: str
    ffmpeg_xfade: str
    supports_audio_crossfade: bool = True
    description: str


def list_supported_transitions() -> list[TransitionSpec]:
    return [
        TransitionSpec(name=k, ffmpeg_xfade=v, description=f"FFmpeg xfade={v} + acrossfade")
        for k, v in sorted(XFADE_TRANSITION_MAP.items())
    ]


def resolve_xfade_name(transition: Transition) -> str:
    custom = str(transition.parameters.get("style") or transition.transition_type).lower()
    if custom in XFADE_TRANSITION_MAP:
        return XFADE_TRANSITION_MAP[custom]
    raise ValueError(f"Unsupported transition style '{custom}'. Supported: {sorted(XFADE_TRANSITION_MAP)}")


def validate_transition_handles(outgoing: Clip, incoming: Clip, duration_seconds: float) -> list[str]:
    """Ensure transition duration does not exceed available clip durations."""
    errors: list[str] = []
    if duration_seconds <= 0:
        errors.append("Transition duration must be positive.")
    out_dur = outgoing.timeline_duration.to_seconds()
    in_dur = incoming.timeline_duration.to_seconds()
    if duration_seconds >= out_dur:
        errors.append(f"Transition duration ({duration_seconds}s) >= outgoing clip duration ({out_dur}s).")
    if duration_seconds >= in_dur:
        errors.append(f"Transition duration ({duration_seconds}s) >= incoming clip duration ({in_dur}s).")
    return errors
