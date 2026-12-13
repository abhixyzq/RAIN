"""Classical Frame Blending Interpolation (Explicitly Non-Neural, Never Labeled RIFE)."""

from __future__ import annotations

from pathlib import Path

import cv2

from rain.core.security import assert_not_source_media, validate_local_path


def interpolate_frames_blend(input_video: Path | str, output_video: Path | str) -> Path:
    """Double frame rate via linear frame blending (classical interpolation, not neural RIFE)."""
    in_p = validate_local_path(input_video, must_exist=True)
    out_p = validate_local_path(output_video)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    assert_not_source_media(out_p, [in_p])

    cap = cv2.VideoCapture(str(in_p))
    if not cap.isOpened():
        raise ValueError(f"Unable to open video: {in_p}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 15.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer = cv2.VideoWriter(str(out_p), cv2.VideoWriter_fourcc(*"mp4v"), fps * 2.0, (w, h))

    ok, prev = cap.read()
    try:
        while ok:
            writer.write(prev)
            ok_nxt, nxt = cap.read()
            if not ok_nxt:
                writer.write(prev)
                break
            mid = cv2.addWeighted(prev, 0.5, nxt, 0.5, 0.0)
            writer.write(mid)
            prev = nxt
            ok = ok_nxt
    finally:
        cap.release()
        writer.release()
    return out_p
