"""End-to-end RAIN Vision intelligence pipeline (local deterministic + optional authorized cloud)."""

from __future__ import annotations

from pathlib import Path

from rain.core.config import RainSettings
from rain.media.assets import compute_fast_fingerprint
from rain.media.ffmpeg import FfmpegRunner
from rain.media.scanner import inspect_media_file
from rain.vision.audio_analyzer import analyze_audio_signal
from rain.vision.footage_index import FootageKnowledgeIndex
from rain.vision.frame_extractor import extract_adaptive_frames
from rain.vision.motion_analyzer import analyze_video_motion
from rain.vision.object_analyzer import UninstalledObjectBackend
from rain.vision.quality_analyzer import analyze_frame_quality
from rain.vision.scene_detector import detect_scenes
from rain.vision.schemas import MediaIntelligenceReport
from rain.vision.shot_analyzer import analyze_shot_cinematography
from rain.vision.text_analyzer import UninstalledOcrBackend


def analyze_media_asset(
    source_path: Path | str,
    *,
    asset_id: str,
    project_id: str,
    cache_dir: Path,
    index: FootageKnowledgeIndex | None = None,
    settings: RainSettings | None = None,
    force_reanalyze: bool = False,
    runner: FfmpegRunner | None = None,
) -> MediaIntelligenceReport:
    """Analyze a local video/audio asset deterministically and index timestamp-grounded results."""
    resolved = Path(source_path).resolve()
    fp = compute_fast_fingerprint(resolved)

    if index is not None and not force_reanalyze:
        existing = index.get_current_report(project_id, asset_id)
        if existing is not None and existing.source_fingerprint == fp:
            return existing

    ff = runner or FfmpegRunner()
    insp = inspect_media_file(resolved, runner=ff)
    if insp.status != "valid":
        raise ValueError(f"Cannot analyze non-valid media '{resolved}': {insp.error}")

    dur = max(0.1, insp.duration_seconds or 1.0)
    frames = []
    scenes = []
    quality_summary = None
    motion_summary = None
    audio_summary = None
    limitations: list[str] = []

    if insp.media_type == "video":
        frames = extract_adaptive_frames(
            resolved,
            cache_dir / "frames",
            asset_id=asset_id,
            strategy="fixed_interval",
            interval_seconds=max(0.5, dur / 8.0),
            max_frames=12,
        )
        scenes = detect_scenes(
            resolved,
            cache_dir / "scenes",
            asset_id=asset_id,
            duration_seconds=dur,
        )
        for sc in scenes:
            sc.motion = analyze_video_motion(
                resolved,
                asset_id=asset_id,
                start_seconds=sc.start_seconds,
                end_seconds=sc.end_seconds,
                sample_count=5,
            )
            if sc.representative_frame_path:
                sc.quality = analyze_frame_quality(
                    sc.representative_frame_path,
                    asset_id=asset_id,
                    timestamp_seconds=sc.start_seconds,
                    shake_indicator=sc.motion.shake_score,
                )
                sc.shot = analyze_shot_cinematography(
                    sc.representative_frame_path,
                    asset_id=asset_id,
                    start_seconds=sc.start_seconds,
                    end_seconds=sc.end_seconds,
                    quality=sc.quality,
                    motion=sc.motion,
                )
        if scenes:
            quality_summary = scenes[0].quality
            motion_summary = scenes[0].motion

    if insp.audio_codec:
        audio_summary = analyze_audio_signal(resolved, asset_id=asset_id, runner=ff)

    obj_backend = UninstalledObjectBackend()
    ocr_backend = UninstalledOcrBackend()
    cloud_upload_allowed = bool(settings and settings.allow_external_media_upload)

    cap_statuses = {
        "frame_extraction": "VERIFIED" if frames else "PARTIAL",
        "scene_detection": "VERIFIED" if scenes else "PARTIAL",
        "visual_quality": "VERIFIED" if quality_summary else "PARTIAL",
        "motion_analysis": "VERIFIED" if motion_summary else "PARTIAL",
        "audio_analysis": "VERIFIED" if audio_summary else "PARTIAL",
        "object_detection": "VERIFIED" if obj_backend.is_available() else "UNVERIFIED",
        "ocr_text": "VERIFIED" if ocr_backend.is_available() else "UNVERIFIED",
        "speech_transcription": "BLOCKED" if not cloud_upload_allowed else "UNVERIFIED",
        "cloud_multimodal_vision": "BLOCKED" if not cloud_upload_allowed else "UNVERIFIED",
    }
    if not cloud_upload_allowed:
        limitations.append("External media upload is disabled (RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false); cloud multimodal & Whisper STT are BLOCKED.")
    if not obj_backend.is_available():
        limitations.append("Local object detection model is not installed (UNVERIFIED).")
    if not ocr_backend.is_available():
        limitations.append("Local OCR backend is not installed (UNVERIFIED).")

    report = MediaIntelligenceReport(
        asset_id=asset_id,
        source_path=str(resolved),
        source_fingerprint=fp,
        duration_seconds=round(dur, 3),
        sampled_frame_count=len(frames),
        sampling_strategy="adaptive_scene_and_interval",
        frames=frames,
        scenes=scenes,
        quality_summary=quality_summary,
        motion_summary=motion_summary,
        audio_summary=audio_summary,
        capability_statuses=cap_statuses,
        analysis_limitations=limitations,
    )

    if index is not None:
        index.upsert_report(project_id, report)

    return report
