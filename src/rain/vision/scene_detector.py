"""Scene & shot segmentation using PySceneDetect + perceptual duplicate detection."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import imagehash
from scenedetect import AdaptiveDetector, ContentDetector, detect

from rain.core.security import validate_local_path
from rain.vision.frame_extractor import extract_adaptive_frames
from rain.vision.schemas import SceneAnalysis


def detect_scenes(
    source_path: Path | str,
    cache_dir: Path,
    *,
    asset_id: str,
    duration_seconds: float,
    detector_mode: Literal["content", "adaptive"] = "content",
    content_threshold: float = 27.0,
) -> list[SceneAnalysis]:
    """Detect hard cuts/adaptive scenes, extract representative thumbnails, and flag duplicates."""
    resolved = validate_local_path(source_path, must_exist=True)
    detector = AdaptiveDetector() if detector_mode == "adaptive" else ContentDetector(threshold=content_threshold)
    boundary_type: Literal["hard_cut", "adaptive_cut", "single_shot"] = (
        "adaptive_cut" if detector_mode == "adaptive" else "hard_cut"
    )

    scene_list = detect(str(resolved), detector)
    if not scene_list:
        raw_bounds = [(0.0, max(0.1, duration_seconds))]
        boundary_type = "single_shot"
    else:
        raw_bounds = [(round(s.seconds, 3), round(e.seconds, 3)) for s, e in scene_list]

    midpoints = [round((s + e) / 2.0, 3) for s, e in raw_bounds]
    rep_frames = extract_adaptive_frames(
        resolved,
        cache_dir,
        asset_id=asset_id,
        strategy="scene_boundary",
        target_timestamps=midpoints,
        max_frames=max(len(midpoints), 1),
        dedup_hamming_threshold=-1,  # Keep 1 representative frame per scene
    )

    scenes: list[SceneAnalysis] = []
    seen_hashes: list[tuple[str, imagehash.ImageHash]] = []

    for idx, (start_s, end_s) in enumerate(raw_bounds):
        dur_s = round(max(0.0, end_s - start_s), 3)
        rep = rep_frames[idx] if idx < len(rep_frames) else None
        phash_str = rep.phash if rep else ""
        dup_scene_id = None
        if phash_str:
            cur_hash = imagehash.hex_to_hash(phash_str)
            for prev_sid, prev_hash in seen_hashes:
                if (cur_hash - prev_hash) <= 3:
                    dup_scene_id = prev_sid
                    break

        sc = SceneAnalysis(
            asset_id=asset_id,
            scene_index=idx,
            start_seconds=start_s,
            end_seconds=end_s,
            duration_seconds=dur_s,
            boundary_type=boundary_type,
            representative_frame_path=rep.frame_path if rep else None,
            representative_phash=phash_str,
            is_duplicate_of_scene_id=dup_scene_id,
        )
        if phash_str and dup_scene_id is None:
            seen_hashes.append((sc.scene_id, imagehash.hex_to_hash(phash_str)))
        scenes.append(sc)

    return scenes


def merge_scenes(scenes: list[SceneAnalysis], index_a: int, index_b: int) -> list[SceneAnalysis]:
    """Merge two adjacent scenes deterministically."""
    if abs(index_a - index_b) != 1:
        raise ValueError("Can only merge adjacent scenes.")
    lo, hi = min(index_a, index_b), max(index_a, index_b)
    if lo < 0 or hi >= len(scenes):
        raise IndexError("Scene index out of range.")
    a, b = scenes[lo], scenes[hi]
    merged = SceneAnalysis(
        asset_id=a.asset_id,
        scene_index=lo,
        start_seconds=a.start_seconds,
        end_seconds=b.end_seconds,
        duration_seconds=round(b.end_seconds - a.start_seconds, 3),
        boundary_type="merged",
        representative_frame_path=a.representative_frame_path,
        representative_phash=a.representative_phash,
    )
    updated = [*scenes[:lo], merged, *scenes[hi + 1 :]]
    for i, s in enumerate(updated):
        s.scene_index = i
    return updated


def split_scene(scenes: list[SceneAnalysis], index: int, split_at_seconds: float) -> list[SceneAnalysis]:
    """Split a scene at an exact timestamp inside its boundaries."""
    if index < 0 or index >= len(scenes):
        raise IndexError("Scene index out of range.")
    target = scenes[index]
    if split_at_seconds <= target.start_seconds or split_at_seconds >= target.end_seconds:
        raise ValueError("split_at_seconds must lie strictly inside scene bounds.")

    left = SceneAnalysis(
        asset_id=target.asset_id,
        scene_index=index,
        start_seconds=target.start_seconds,
        end_seconds=split_at_seconds,
        duration_seconds=round(split_at_seconds - target.start_seconds, 3),
        boundary_type="split",
        representative_frame_path=target.representative_frame_path,
        representative_phash=target.representative_phash,
    )
    right = SceneAnalysis(
        asset_id=target.asset_id,
        scene_index=index + 1,
        start_seconds=split_at_seconds,
        end_seconds=target.end_seconds,
        duration_seconds=round(target.end_seconds - split_at_seconds, 3),
        boundary_type="split",
        representative_frame_path=target.representative_frame_path,
        representative_phash=target.representative_phash,
    )
    updated = [*scenes[:index], left, right, *scenes[index + 1 :]]
    for i, s in enumerate(updated):
        s.scene_index = i
    return updated
