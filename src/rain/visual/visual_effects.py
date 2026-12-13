"""Tracked Visual Effects & FFmpeg/OpenCV Execution Helpers (Phase 07)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from rain.core.security import sanitize_filter_param, validate_local_path
from rain.edit.text_overlay import resolve_system_font
from rain.visual.background_engine import apply_selective_background_effect, composite_foreground_over_background
from rain.visual.schemas import ObjectTrack, PlanarTrackResult, ReframingPlan, TrackingPoint


def build_tracked_drawtext_filter(
    text: str,
    *,
    timestamps: list[float],
    x_coords: list[float],
    y_coords: list[float],
    offset_x: int = 0,
    offset_y: int = -40,
    font_size: int = 36,
    font_color: str = "white",
    sample_step: int = 4,
) -> str:
    """Compile a tracked text label into an FFmpeg `drawtext` filter with piecewise `x`/`y` expressions."""
    safe_text = sanitize_filter_param(text).replace(":", r"\:").replace("'", "")
    font_path = resolve_system_font(text)
    font_arg = f":fontfile='{font_path.replace(chr(92), '/').replace(':', chr(92) + ':')}'" if font_path else ""

    pts = list(zip(timestamps, x_coords, y_coords))[:: max(1, sample_step)]
    if not pts:
        return f"drawtext=text='{safe_text}'{font_arg}:fontsize={font_size}:fontcolor={font_color}:x=40:y=40"

    def _expr(coords: list[tuple[float, float]]) -> str:
        if len(coords) == 1:
            return f"{coords[0][1]:.1f}"
        expr = f"{coords[-1][1]:.1f}"
        for i in range(len(coords) - 2, -1, -1):
            t0, v0 = coords[i]
            t1, v1 = coords[i + 1]
            dt = max(1e-4, t1 - t0)
            seg = f"({v0:.1f}+({v1 - v0:.1f})*(t-{t0:.3f})/{dt:.3f})"
            expr = f"if(between(t,{t0:.3f},{t1:.3f}),{seg},{expr})"
        return f"'{expr}'"

    x_expr = _expr([(t, x + offset_x) for t, x, _ in pts])
    y_expr = _expr([(t, y + offset_y) for t, _, y in pts])
    return (
        f"drawtext=text='{safe_text}'{font_arg}:fontsize={font_size}:fontcolor={font_color}"
        f":box=1:boxcolor=black@0.55:boxborderw=8:x={x_expr}:y={y_expr}"
    )


def render_tracked_reframe_and_selective_video(
    input_video: Path | str,
    output_video: Path | str,
    *,
    track: ObjectTrack | None = None,
    reframe_plan: ReframingPlan | None = None,
    selective_mode: str | None = None,
    label_text: str | None = None,
    bg_replacement_bgr: np.ndarray | None = None,
) -> Path:
    """Process frames deterministically with subject-aware reframing, selective BG effect, and tracked label."""
    in_path = validate_local_path(input_video, must_exist=True)
    out_path = validate_local_path(output_video)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(in_path))
    if not cap.isOpened():
        raise ValueError(f"Unable to open input video: {in_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    out_w = reframe_plan.target_width if reframe_plan else src_w
    out_h = reframe_plan.target_height if reframe_plan else src_h
    writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (out_w, out_h))

    box_by_idx = {f.frame_index: f.bbox for f in track.frames} if track else {}
    crop_by_idx = {i: c for i, c in enumerate(reframe_plan.crop_frames)} if reframe_plan else {}

    idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            box = box_by_idx.get(idx)

            if selective_mode and box is not None:
                mask = np.zeros((src_h, src_w), dtype=np.uint8)
                x1, y1 = max(0, int(box.x)), max(0, int(box.y))
                x2, y2 = min(src_w, int(box.x2)), min(src_h, int(box.y2))
                cv2.rectangle(mask, (x1, y1), (x2, y2), 255, -1)
                if bg_replacement_bgr is not None and selective_mode == "replace":
                    frame = composite_foreground_over_background(frame, mask, bg_replacement_bgr, feather_px=4)
                else:
                    frame = apply_selective_background_effect(frame, mask, mode=selective_mode)

            if label_text and box is not None:
                tx = max(10, int(box.x))
                ty = max(28, int(box.y) - 10)
                cv2.rectangle(frame, (tx - 4, ty - 22), (tx + len(label_text) * 11 + 8, ty + 6), (0, 0, 0), -1)
                cv2.putText(frame, label_text, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2, cv2.LINE_AA)

            if reframe_plan is not None:
                cf = crop_by_idx.get(idx, reframe_plan.crop_frames[-1] if reframe_plan.crop_frames else None)
                if cf is not None:
                    cropped = frame[cf.y : cf.y + cf.crop_height, cf.x : cf.x + cf.crop_width]
                    frame = cv2.resize(cropped, (out_w, out_h), interpolation=cv2.INTER_LINEAR)

            writer.write(frame)
            idx += 1
    finally:
        cap.release()
        writer.release()

    return out_path


def render_planar_perspective_overlay(
    input_video: Path | str,
    overlay_bgr: np.ndarray,
    planar_track: PlanarTrackResult,
    output_video: Path | str,
) -> Path:
    """Warp an overlay graphic onto a tracked planar surface using RANSAC homographies."""
    in_path = validate_local_path(input_video, must_exist=True)
    out_path = validate_local_path(output_video)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(in_path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

    oh, ow = overlay_bgr.shape[:2]
    src_quad = np.array([[0, 0], [ow - 1, 0], [ow - 1, oh - 1], [0, oh - 1]], dtype=np.float32)
    pose_by_idx = {p.frame_index: p for p in planar_track.poses}

    idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            pose = pose_by_idx.get(idx)
            if pose is not None and pose.visible:
                dst_quad = np.array(pose.corner_pins, dtype=np.float32)
                M = cv2.getPerspectiveTransform(src_quad, dst_quad)
                warped = cv2.warpPerspective(overlay_bgr, M, (w, h))
                mask = cv2.warpPerspective(np.full((oh, ow), 255, dtype=np.uint8), M, (w, h))
                frame = composite_foreground_over_background(warped, mask, frame, feather_px=1)
            writer.write(frame)
            idx += 1
    finally:
        cap.release()
        writer.release()

    return out_path
