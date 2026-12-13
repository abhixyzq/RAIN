"""Intelligent adaptive frame sampling, deduplication, and caching."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Literal

import cv2
import imagehash
from PIL import Image

from rain.core.security import assert_not_source_media, validate_local_path
from rain.vision.schemas import FrameAnalysis


def _compute_phash(bgr_frame: object) -> str:
    rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(rgb)
    return str(imagehash.phash(pil_img))


def extract_adaptive_frames(
    source_path: Path | str,
    cache_dir: Path,
    *,
    asset_id: str,
    strategy: Literal["fixed_interval", "scene_boundary", "keyframe", "motion_aware"] = "fixed_interval",
    interval_seconds: float = 1.0,
    target_timestamps: list[float] | None = None,
    max_frames: int = 24,
    max_width: int = 640,
    dedup_hamming_threshold: int = 4,
) -> list[FrameAnalysis]:
    """Sample frames cleanly with exact source timestamps, aspect preservation, phash dedup, and caching."""
    resolved = validate_local_path(source_path, must_exist=True)
    out_dir = (cache_dir / asset_id).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(resolved))
    if not cap.isOpened():
        raise ValueError(f"OpenCV could not open video: '{resolved}'")

    try:
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        duration = total_frames / fps if fps > 0 and total_frames > 0 else 0.0

        if target_timestamps:
            timestamps = sorted({max(0.0, min(t, max(0.0, duration - 0.05))) for t in target_timestamps})[:max_frames]
        else:
            step = max(0.25, interval_seconds)
            if duration > 0 and (duration / step) > max_frames:
                step = duration / max_frames
            timestamps = []
            t = 0.0
            while t < max(duration, 0.1) and len(timestamps) < max_frames:
                timestamps.append(round(t, 3))
                t += step

        results: list[FrameAnalysis] = []
        seen_hashes: list[tuple[str, imagehash.ImageHash]] = []
        prev_gray = None

        for ts in timestamps:
            cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue

            actual_ts = round((cap.get(cv2.CAP_PROP_POS_MSEC) or (ts * 1000.0)) / 1000.0, 3)
            frame_idx = int(cap.get(cv2.CAP_PROP_POS_FRAMES) or round(actual_ts * fps))

            # Motion-aware filtering when requested
            if strategy == "motion_aware":
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                if prev_gray is not None:
                    diff = float(cv2.absdiff(gray, prev_gray).mean())
                    if diff < 1.5 and results:
                        prev_gray = gray
                        continue
                prev_gray = gray

            h, w = frame.shape[:2]
            if w > max_width:
                scale = max_width / float(w)
                new_w = max_width
                new_h = max(2, int(round(h * scale)) // 2 * 2)
                frame = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)
                h, w = frame.shape[:2]

            phash_str = _compute_phash(frame)
            phash_obj = imagehash.hex_to_hash(phash_str)
            dup_of = None
            for prev_id, prev_hash in seen_hashes:
                if (phash_obj - prev_hash) <= dedup_hamming_threshold:
                    dup_of = prev_id
                    break

            frame_id = str(uuid.uuid4())
            frame_file = (out_dir / f"frame_{frame_idx:06d}_{actual_ts:.2f}s.jpg").resolve()
            assert_not_source_media(frame_file, [resolved])
            if not frame_file.is_file():
                cv2.imwrite(str(frame_file), frame, [cv2.IMWRITE_JPEG_QUALITY, 90])

            if dup_of is None:
                seen_hashes.append((frame_id, phash_obj))

            results.append(
                FrameAnalysis(
                    frame_id=frame_id,
                    asset_id=asset_id,
                    source_path=str(resolved),
                    frame_path=str(frame_file),
                    timestamp_seconds=actual_ts,
                    frame_index=frame_idx,
                    width=w,
                    height=h,
                    phash=phash_str,
                    sampling_strategy=strategy,
                    is_duplicate_of=dup_of,
                )
            )

        return results
    finally:
        cap.release()
