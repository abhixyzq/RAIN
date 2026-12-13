"""Subject-Aware Dynamic Reframing using Real ObjectTrack Trajectories."""

from __future__ import annotations

from typing import Literal

from rain.edit.compositing import ASPECT_PRESETS
from rain.visual.schemas import ObjectTrack, ReframingCropFrame, ReframingPlan


def build_subject_reframing_plan(
    track: ObjectTrack | None,
    *,
    asset_id: str,
    source_width: int,
    source_height: int,
    duration_seconds: float,
    fps: float = 30.0,
    target_aspect: str = "9:16",
    framing_mode: Literal["center", "rule_of_thirds"] = "center",
    smoothing_alpha: float = 0.25,
) -> ReframingPlan:
    """Compute a smoothed, subject-aware crop plan from an ObjectTrack (with explicit fallback)."""
    if target_aspect not in ASPECT_PRESETS:
        raise ValueError(f"Unsupported aspect preset '{target_aspect}'. Valid: {list(ASPECT_PRESETS)}")
    out_w, out_h = ASPECT_PRESETS[target_aspect]
    target_ratio = out_w / float(out_h)

    # Compute largest crop window inside source_width x source_height matching target_ratio
    if source_width / float(source_height) >= target_ratio:
        crop_h = source_height
        crop_w = max(2, int(round(crop_h * target_ratio)) & ~1)
    else:
        crop_w = source_width
        crop_h = max(2, int(round(crop_w / target_ratio)) & ~1)

    total_frames = max(1, int(round(duration_seconds * fps)))
    by_idx = {f.frame_index: f.bbox for f in track.frames} if track else {}

    # Anchor x-offset ratio for center (0.5) vs rule-of-thirds (0.38)
    anchor_x_ratio = 0.5 if framing_mode == "center" else 0.38
    anchor_y_ratio = 0.45  # slight headroom preference

    smooth_cx = source_width / 2.0
    smooth_cy = source_height / 2.0
    crop_frames: list[ReframingCropFrame] = []
    loss_count = 0

    for idx in range(total_frames):
        ts = round(idx / fps, 4)
        box = by_idx.get(idx)
        fallback = False
        if box is not None:
            tx, ty = box.center
            smooth_cx = (1.0 - smoothing_alpha) * smooth_cx + smoothing_alpha * tx
            smooth_cy = (1.0 - smoothing_alpha) * smooth_cy + smoothing_alpha * ty
        else:
            fallback = True
            loss_count += 1

        cx = int(round(smooth_cx - crop_w * anchor_x_ratio))
        cy = int(round(smooth_cy - crop_h * anchor_y_ratio))
        cx = max(0, min(source_width - crop_w, cx))
        cy = max(0, min(source_height - crop_h, cy))

        crop_frames.append(
            ReframingCropFrame(
                timestamp_sec=ts,
                x=cx,
                y=cy,
                crop_width=crop_w,
                crop_height=crop_h,
                fallback_used=fallback,
            )
        )

    return ReframingPlan(
        asset_id=asset_id,
        target_aspect=target_aspect,
        target_width=out_w,
        target_height=out_h,
        track_id=track.track_id if track else None,
        framing_mode=framing_mode,
        crop_frames=crop_frames,
        tracking_loss_frames=loss_count,
    )
