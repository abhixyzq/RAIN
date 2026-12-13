"""Reference Video Intelligence: extracts measured editing/style patterns without copying assets."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import numpy as np

from rain.media.ffmpeg import FfmpegRunner
from rain.media.scanner import inspect_media_file
from rain.vision.audio_analyzer import analyze_audio_signal
from rain.vision.motion_analyzer import analyze_video_motion
from rain.vision.quality_analyzer import analyze_frame_quality
from rain.vision.scene_detector import detect_scenes
from rain.vision.schemas import ReferenceStyleReport


def analyze_reference_video(
    source_path: Path | str,
    cache_dir: Path,
    *,
    asset_id: str,
    runner: FfmpegRunner | None = None,
) -> ReferenceStyleReport:
    """Measure cut frequency, shot durations, brightness/saturation, motion, and BPM of a reference video."""
    ff = runner or FfmpegRunner()
    insp = inspect_media_file(source_path, runner=ff)
    if insp.status != "valid" or insp.media_type != "video":
        raise ValueError(f"Reference analysis requires a valid video: '{source_path}'")

    duration = max(0.1, insp.duration_seconds or 1.0)
    scenes = detect_scenes(source_path, cache_dir, asset_id=asset_id, duration_seconds=duration)
    durs = [s.duration_seconds for s in scenes] or [duration]
    avg_dur = round(float(np.mean(durs)), 3)
    min_dur = round(float(np.min(durs)), 3)
    max_dur = round(float(np.max(durs)), 3)
    cuts_per_min = round((max(0, len(scenes) - 1) / duration) * 60.0, 2)

    if cuts_per_min >= 25.0 or avg_dur <= 1.5:
        pacing: Literal["slow", "moderate", "fast", "dynamic"] = "fast"
    elif cuts_per_min >= 10.0:
        pacing = "dynamic"
    elif cuts_per_min >= 4.0:
        pacing = "moderate"
    else:
        pacing = "slow"

    brightness_vals: list[float] = []
    sat_vals: list[float] = []
    for s in scenes[:12]:
        if s.representative_frame_path:
            q = analyze_frame_quality(s.representative_frame_path, asset_id=asset_id, timestamp_seconds=s.start_seconds)
            brightness_vals.append(q.brightness_mean)
            sat_vals.append(q.saturation_mean)

    mean_bright = round(float(np.mean(brightness_vals)), 2) if brightness_vals else 0.0
    mean_sat = round(float(np.mean(sat_vals)), 2) if sat_vals else 0.0

    motion = analyze_video_motion(source_path, asset_id=asset_id, sample_count=6)
    dom_motion = "static" if motion.is_static_camera else motion.motion_intensity

    est_bpm = None
    if insp.audio_codec:
        aud = analyze_audio_signal(source_path, asset_id=asset_id, runner=ff)
        est_bpm = aud.estimated_bpm

    has_intro_fade = bool(scenes and scenes[0].representative_frame_path and analyze_frame_quality(scenes[0].representative_frame_path, asset_id=asset_id).black_frame_detected)
    has_outro_fade = bool(scenes and scenes[-1].representative_frame_path and analyze_frame_quality(scenes[-1].representative_frame_path, asset_id=asset_id).black_frame_detected)

    return ReferenceStyleReport(
        asset_id=asset_id,
        source_path=str(insp.file_path),
        duration_seconds=round(duration, 3),
        aspect_ratio=insp.display_aspect_ratio or f"{insp.width}x{insp.height}",
        scene_count=len(scenes),
        avg_shot_duration_seconds=avg_dur,
        min_shot_duration_seconds=min_dur,
        max_shot_duration_seconds=max_dur,
        cuts_per_minute=cuts_per_min,
        pacing_profile=pacing,
        mean_brightness=mean_bright,
        mean_saturation=mean_sat,
        dominant_camera_motion=dom_motion,
        estimated_bpm=est_bpm,
        has_intro_fade=has_intro_fade,
        has_outro_fade=has_outro_fade,
        measured_notes=[
            f"Detected {len(scenes)} scene(s) across {duration:.2f}s ({cuts_per_min} cuts/min).",
            f"Mean luminance={mean_bright}, mean saturation={mean_sat}.",
        ],
        inferred_style_notes=[
            f"Inferred pacing profile: {pacing}.",
            "Reference used strictly for pacing/color/structure inspiration; no copyrighted assets copied.",
        ],
    )
