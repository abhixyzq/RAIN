"""Effect Graph Compiler: converts ordered canonical clip effects into validated FFmpeg filters."""

from __future__ import annotations

from pathlib import Path

from rain.edit.color_correction import ColorCorrectionParams, build_color_correction_filters
from rain.edit.color_grading import ColorGradeParams, build_color_grade_filters, validate_cube_lut
from rain.edit.keyframes import to_ffmpeg_piecewise_expr
from rain.edit.text_overlay import TextOverlayParams, build_drawtext_filter
from rain.timeline.models import Clip


def _escape_lut_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:")


def compile_clip_video_filters(
    clip: Clip,
    *,
    target_w: int,
    target_h: int,
    clip_duration_seconds: float,
    fps_str: str,
) -> list[str]:
    """Compile ordered enabled video effects on `clip` into FFmpeg filtergraph stages."""
    filters: list[str] = []

    for eff in sorted(clip.effects, key=lambda e: e.order):
        if not eff.enabled:
            continue
        etype = eff.effect_type
        p = eff.parameters

        if etype == "color_correction":
            filters.extend(build_color_correction_filters(ColorCorrectionParams.model_validate(p)))
        elif etype == "color_grade":
            filters.extend(build_color_grade_filters(ColorGradeParams.model_validate(p)))
        elif etype == "lut_3d":
            lut_path = validate_cube_lut(str(p.get("lut_path", "")))
            filters.append(f"lut3d=file='{_escape_lut_path(lut_path)}'")
        elif etype == "keyframed_zoom":
            s_scale = float(p.get("start_scale", 1.0))
            e_scale = float(p.get("end_scale", 1.15))
            if eff.keyframes:
                z_expr = to_ffmpeg_piecewise_expr(eff.keyframes, "scale", s_scale)
            else:
                dur = max(0.1, clip_duration_seconds)
                z_expr = f"({s_scale:.4f}+({e_scale - s_scale:.4f})*min(1,t/{dur:.4f}))"
            # Use scale+crop eval=frame for smooth keyframed zoom at exact output fps/res
            filters.append(
                f"scale=w='trunc(iw*({z_expr})/2)*2':h='trunc(ih*({z_expr})/2)*2':eval=frame,"
                f"crop={target_w}:{target_h}:(iw-{target_w})/2:(ih-{target_h})/2"
            )
        elif etype == "keyframed_opacity":
            if eff.keyframes:
                op_expr = to_ffmpeg_piecewise_expr(eff.keyframes, "opacity", float(p.get("opacity", 1.0)))
                filters.append(f"format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='255*({op_expr})'")
            else:
                op = float(p.get("opacity", 1.0))
                filters.append(f"format=rgba,colorchannelmixer=aa={op:.3f}")
        elif etype == "text_overlay":
            params = TextOverlayParams.model_validate(p)
            filters.append(build_drawtext_filter(params))
        elif etype == "tracked_text":
            from rain.visual.visual_effects import build_tracked_drawtext_filter

            filters.append(
                build_tracked_drawtext_filter(
                    str(p.get("text", "RAIN")),
                    timestamps=[float(t) for t in p.get("timestamps", [0.0])],
                    x_coords=[float(x) for x in p.get("x_coords", [40.0])],
                    y_coords=[float(y) for y in p.get("y_coords", [40.0])],
                    offset_x=int(p.get("offset_x", 0)),
                    offset_y=int(p.get("offset_y", -40)),
                    font_size=int(p.get("font_size", 36)),
                    font_color=str(p.get("font_color", "white")),
                )
            )
        elif etype == "fade_in":
            d = float(p.get("duration", 0.5))
            filters.append(f"fade=t=in:st=0:d={d:.3f}")
        elif etype == "fade_out":
            d = float(p.get("duration", 0.5))
            st = max(0.0, clip_duration_seconds - d)
            filters.append(f"fade=t=out:st={st:.3f}:d={d:.3f}")

    return filters


def compile_clip_audio_filters(clip: Clip, *, clip_duration_seconds: float) -> list[str]:
    """Compile ordered enabled audio effects on `clip`."""
    filters: list[str] = []
    for eff in sorted(clip.effects, key=lambda e: e.order):
        if not eff.enabled:
            continue
        etype = eff.effect_type
        p = eff.parameters
        if etype == "fade_in":
            d = float(p.get("duration", 0.5))
            filters.append(f"afade=t=in:st=0:d={d:.3f}")
        elif etype == "fade_out":
            d = float(p.get("duration", 0.5))
            st = max(0.0, clip_duration_seconds - d)
            filters.append(f"afade=t=out:st={st:.3f}:d={d:.3f}")
        elif etype == "audio_loudnorm":
            lufs = float(p.get("target_lufs", -16.0))
            filters.append(f"loudnorm=I={lufs:.1f}:TP=-1.5:LRA=11")
        elif etype == "audio_pan":
            pan = max(-1.0, min(1.0, float(p.get("pan", 0.0))))
            left_g = round(min(1.0, 1.0 - max(0.0, pan)), 3)
            right_g = round(min(1.0, 1.0 + min(0.0, pan)), 3)
            filters.append(f"pan=stereo|c0={left_g}*c0|c1={right_g}*c1")
    return filters
