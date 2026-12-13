"""Integration tests for Phase 07 Ground-Truth Tracking, Subject Reframing, Selective Effects & Tracked Text."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from rain.media.assets import compute_full_sha256
from rain.media.ffmpeg import FfmpegRunner
from rain.media.scanner import inspect_media_file
from rain.render.ffmpeg_backend import FfmpegRenderBackend
from rain.timeline.models import Clip, Effect, RationalTime
from rain.timeline.operations import TimelineEditor
from rain.timeline.persistence import create_project
from rain.visual.multi_object_tracker import track_objects_in_video
from rain.visual.schemas import BoundingBox
from rain.visual.subject_reframing import build_subject_reframing_plan
from rain.visual.visual_effects import render_tracked_reframe_and_selective_video


def test_phase07_ground_truth_tracking_reframe_and_render(tmp_path: Path) -> None:
    src = tmp_path / "gt_product.mp4"
    w, h, fps, n_frames = 640, 360, 15.0, 30
    gt_boxes: dict[int, BoundingBox] = {}

    writer = cv2.VideoWriter(str(src), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for i in range(n_frames):
        frame = np.full((h, w, 3), (50, 70, 50), dtype=np.uint8)
        cx = 120 + i * 12
        cy = 180
        bw, bh = 80, 100
        x1, y1 = cx - bw // 2, cy - bh // 2
        cv2.rectangle(frame, (x1, y1), (x1 + bw, y1 + bh), (20, 30, 235), -1)
        gt_boxes[i] = BoundingBox(x=float(x1), y=float(y1), width=float(bw), height=float(bh), frame_width=w, frame_height=h)
        writer.write(frame)
    writer.release()

    sha_before = compute_full_sha256(src)
    tracks = track_objects_in_video(src, asset_id="gt1", query="red")
    assert len(tracks) >= 1
    tr = tracks[0]

    # Measure ground-truth accuracy (IoU and center error)
    ious = [f.bbox.iou(gt_boxes[f.frame_index]) for f in tr.frames if f.frame_index in gt_boxes]
    errs = [
        float(np.hypot(f.bbox.center[0] - gt_boxes[f.frame_index].center[0], f.bbox.center[1] - gt_boxes[f.frame_index].center[1]))
        for f in tr.frames
        if f.frame_index in gt_boxes
    ]
    assert np.mean(ious) > 0.70
    assert np.mean(errs) < 15.0

    # Subject-aware 9:16 vertical reframe + selective background desaturation + tracked label
    plan = build_subject_reframing_plan(
        tr, asset_id="gt1", source_width=w, source_height=h, duration_seconds=n_frames / fps, fps=fps, target_aspect="9:16"
    )
    reframed_out = render_tracked_reframe_and_selective_video(
        src,
        tmp_path / "reframed_9x16.mp4",
        track=tr,
        reframe_plan=plan,
        selective_mode="desaturate",
        label_text="Product A",
    )
    info = inspect_media_file(reframed_out)
    assert info.status == "valid"
    assert info.width == 1080 and info.height == 1920

    # Also test FFmpegRenderBackend `tracked_text` compilation on a clip
    proj, _ = create_project("Phase 07 Tracked Text", tmp_path / "projects", width=640, height=360, fps_num=15)
    ed = TimelineEditor(proj)
    vt = ed.project.get_active_timeline().tracks[0]
    ed.add_clip(
        vt.id,
        Clip(
            name="TrackedClip",
            source_path=str(src),
            source_in=RationalTime(value=0, rate_num=15),
            source_out=RationalTime(value=30, rate_num=15),
            timeline_start=RationalTime(value=0, rate_num=15),
            effects=[
                Effect(
                    effect_type="tracked_text",
                    parameters={
                        "text": "RAIN Product",
                        "timestamps": [f.timestamp_sec for f in tr.frames],
                        "x_coords": [f.bbox.x for f in tr.frames],
                        "y_coords": [f.bbox.y for f in tr.frames],
                    },
                )
            ],
        ),
    )
    res = FfmpegRenderBackend(runner=FfmpegRunner()).render(ed.project, tmp_path / "tracked_ffmpeg.mp4")
    assert Path(res.output_path).is_file()
    assert compute_full_sha256(src) == sha_before
