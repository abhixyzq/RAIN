"""FFmpeg-based rendering backend with hardware acceleration and software fallback."""

from __future__ import annotations

import time
from pathlib import Path

from rain.core.logging import get_logger
from rain.core.security import assert_not_source_media, validate_local_path
from rain.media.ffmpeg import FfmpegExecutionError, FfmpegRunner
from rain.media.hwaccel import test_hardware_acceleration
from rain.media.scanner import inspect_media_file
from rain.render.base import RenderBackend, RenderResult, UnsupportedRenderOperationError
from rain.timeline.models import PHASE_02_EXECUTABLE_EFFECTS, Clip, Project, Timeline
from rain.timeline.operations import TimelineValidationError, validate_timeline

logger = get_logger("render.ffmpeg")


class FfmpegRenderBackend(RenderBackend):
    """Render canonical RAIN timelines using FFmpeg filtergraphs."""

    def __init__(self, runner: FfmpegRunner | None = None) -> None:
        self.runner = runner or FfmpegRunner()

    @property
    def backend_name(self) -> str:
        return "ffmpeg"

    def validate_for_render(self, timeline: Timeline) -> list[str]:
        errors = validate_timeline(timeline)
        video_clips = [
            c
            for t in timeline.tracks
            if t.kind == "video" and t.visible
            for c in t.clips
        ]
        if not video_clips:
            errors.append("Timeline has no visible video clips to render.")

        for track in timeline.tracks:
            for clip in track.clips:
                for eff in clip.effects:
                    if eff.enabled and eff.effect_type not in PHASE_02_EXECUTABLE_EFFECTS:
                        errors.append(
                            f"Unsupported effect '{eff.effect_type}' on clip '{clip.name}' for Phase 02 FFmpeg renderer."
                        )
                if clip.reverse:
                    errors.append(f"Reverse playback on clip '{clip.name}' is not supported by Phase 02 renderer.")
        return errors

    def render(self, project: Project, output_path: Path) -> RenderResult:
        timeline = project.get_active_timeline()
        errors = self.validate_for_render(timeline)
        if errors:
            # Distinguish unsupported operations explicitly
            if any("Unsupported effect" in e or "Reverse playback" in e for e in errors):
                raise UnsupportedRenderOperationError("; ".join(errors))
            raise TimelineValidationError("; ".join(errors))

        resolved_out = validate_local_path(output_path)
        resolved_out.parent.mkdir(parents=True, exist_ok=True)

        all_sources = [Path(c.source_path) for t in timeline.tracks for c in t.clips]
        assert_not_source_media(resolved_out, all_sources)

        out_cfg = project.output_settings
        target_w = out_cfg.width
        target_h = out_cfg.height
        target_fps = f"{out_cfg.frame_rate_num}/{out_cfg.frame_rate_den}"

        video_clips: list[Clip] = sorted(
            [c for t in timeline.tracks if t.kind == "video" and t.visible for c in t.clips],
            key=lambda c: c.timeline_start.to_seconds(),
        )
        audio_clips: list[Clip] = sorted(
            [c for t in timeline.tracks if t.kind == "audio" and not t.muted for c in t.clips],
            key=lambda c: c.timeline_start.to_seconds(),
        )

        # Probe source files to know which inputs have audio streams
        input_paths: list[Path] = []
        input_index_by_key: dict[str, int] = {}
        has_audio_map: dict[str, bool] = {}

        for clip in [*video_clips, *audio_clips]:
            src = validate_local_path(clip.source_path, must_exist=True)
            key = str(src)
            if key not in input_index_by_key:
                insp = inspect_media_file(src, runner=self.runner)
                if insp.status != "valid":
                    raise ValueError(f"Invalid source media '{src}': {insp.error}")
                input_index_by_key[key] = len(input_paths)
                input_paths.append(src)
                has_audio_map[key] = bool(insp.audio_codec)

        filter_parts: list[str] = []
        v_labels: list[str] = []
        a_mix_labels: list[str] = []

        # Build video clip chains (sequential composition with trim, speed, scale, aspect-ratio pad, fades)
        for idx, clip in enumerate(video_clips):
            src_key = str(Path(clip.source_path).resolve())
            in_idx = input_index_by_key[src_key]
            s_in = clip.source_in.to_seconds()
            s_out = clip.source_out.to_seconds()
            clip_dur = clip.timeline_duration.to_seconds()

            v_chain = [
                f"[{in_idx}:v]trim=start={s_in:.4f}:end={s_out:.4f}",
                "setpts=PTS-STARTPTS",
            ]
            if abs(clip.speed - 1.0) > 1e-4:
                v_chain.append(f"setpts=PTS/{clip.speed:.4f}")
            v_chain.extend([
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=decrease",
                f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2",
                "setsar=1",
                f"fps={target_fps}",
                "format=yuv420p",
            ])

            for eff in sorted(clip.effects, key=lambda e: e.order):
                if not eff.enabled:
                    continue
                if eff.effect_type == "fade_in":
                    d = float(eff.parameters.get("duration", 0.5))
                    v_chain.append(f"fade=t=in:st=0:d={d:.3f}")
                elif eff.effect_type == "fade_out":
                    d = float(eff.parameters.get("duration", 0.5))
                    st = max(0.0, clip_dur - d)
                    v_chain.append(f"fade=t=out:st={st:.3f}:d={d:.3f}")

            v_out_label = f"[v{idx}]"
            filter_parts.append(",".join(v_chain) + v_out_label)
            v_labels.append(v_out_label)

            # Include embedded audio from video clip if source has audio and track isn't muted
            if has_audio_map.get(src_key, False) and clip.volume > 0:
                delay_ms = int(round(clip.timeline_start.to_seconds() * 1000))
                a_chain = [
                    f"[{in_idx}:a]atrim=start={s_in:.4f}:end={s_out:.4f}",
                    "asetpts=PTS-STARTPTS",
                    f"volume={clip.volume:.3f}",
                    f"adelay={delay_ms}|{delay_ms}",
                ]
                a_label = f"[va{idx}]"
                filter_parts.append(",".join(a_chain) + a_label)
                a_mix_labels.append(a_label)

        # Concat video clips
        if len(v_labels) == 1:
            filter_parts.append(f"{v_labels[0]}copy[vout]")
        else:
            filter_parts.append(f"{''.join(v_labels)}concat=n={len(v_labels)}:v=1:a=0[vout]")

        # Dedicated audio tracks
        for idx, clip in enumerate(audio_clips):
            src_key = str(Path(clip.source_path).resolve())
            if not has_audio_map.get(src_key, False) or clip.volume <= 0:
                continue
            in_idx = input_index_by_key[src_key]
            s_in = clip.source_in.to_seconds()
            s_out = clip.source_out.to_seconds()
            clip_dur = clip.timeline_duration.to_seconds()
            delay_ms = int(round(clip.timeline_start.to_seconds() * 1000))

            a_chain = [
                f"[{in_idx}:a]atrim=start={s_in:.4f}:end={s_out:.4f}",
                "asetpts=PTS-STARTPTS",
                f"volume={clip.volume:.3f}",
            ]
            for eff in sorted(clip.effects, key=lambda e: e.order):
                if not eff.enabled:
                    continue
                if eff.effect_type == "fade_in":
                    d = float(eff.parameters.get("duration", 0.5))
                    a_chain.append(f"afade=t=in:st=0:d={d:.3f}")
                elif eff.effect_type == "fade_out":
                    d = float(eff.parameters.get("duration", 0.5))
                    st = max(0.0, clip_dur - d)
                    a_chain.append(f"afade=t=out:st={st:.3f}:d={d:.3f}")
            a_chain.append(f"adelay={delay_ms}|{delay_ms}")

            a_label = f"[aa{idx}]"
            filter_parts.append(",".join(a_chain) + a_label)
            a_mix_labels.append(a_label)

        has_output_audio = bool(a_mix_labels)
        if len(a_mix_labels) == 1:
            filter_parts.append(f"{a_mix_labels[0]}acopy[aout]")
        elif len(a_mix_labels) > 1:
            filter_parts.append(
                f"{''.join(a_mix_labels)}amix=inputs={len(a_mix_labels)}:duration=longest:normalize=0[aout]"
            )

        filter_complex = ";".join(filter_parts)

        hw_report = test_hardware_acceleration(runner=self.runner)
        selection = hw_report.preferred_hevc if out_cfg.codec == "hevc" else hw_report.preferred_h264
        chosen_encoder = (
            selection.encoder
            if out_cfg.prefer_hardware
            else ("libx265" if out_cfg.codec == "hevc" else "libx264")
        )
        fallback_used = not out_cfg.prefer_hardware or selection.fallback_used

        def _build_cmd(enc: str) -> list[str]:
            cmd = ["-y"]
            for p in input_paths:
                cmd.extend(["-i", str(p)])
            cmd.extend(["-filter_complex", filter_complex, "-map", "[vout]"])
            if has_output_audio:
                cmd.extend(["-map", "[aout]", "-c:a", "aac", "-b:a", out_cfg.audio_bitrate])
            else:
                cmd.append("-an")
            cmd.extend(["-c:v", enc])
            if enc.startswith("libx"):
                cmd.extend(["-preset", "medium", "-crf", str(out_cfg.quality_crf)])
            else:
                cmd.extend(["-global_quality", str(out_cfg.quality_crf)])
            cmd.extend(["-movflags", "+faststart", str(resolved_out)])
            return cmd

        start_time = time.monotonic()
        used_encoder = chosen_encoder
        try:
            self.runner.run_ffmpeg(
                _build_cmd(chosen_encoder),
                output_path=resolved_out,
                expected_duration_seconds=timeline.duration.to_seconds(),
                timeout=600.0,
            )
        except FfmpegExecutionError:
            sw_enc = "libx265" if out_cfg.codec == "hevc" else "libx264"
            if chosen_encoder == sw_enc:
                resolved_out.unlink(missing_ok=True)
                raise
            logger.warning("Hardware render encoder '%s' failed; falling back to '%s'.", chosen_encoder, sw_enc)
            used_encoder = sw_enc
            fallback_used = True
            try:
                self.runner.run_ffmpeg(
                    _build_cmd(sw_enc),
                    output_path=resolved_out,
                    expected_duration_seconds=timeline.duration.to_seconds(),
                    timeout=600.0,
                )
            except Exception:
                resolved_out.unlink(missing_ok=True)
                raise

        render_elapsed = round(time.monotonic() - start_time, 3)
        verified = inspect_media_file(resolved_out, runner=self.runner)
        if verified.status != "valid":
            resolved_out.unlink(missing_ok=True)
            raise RuntimeError(f"Rendered output failed FFprobe validation: {verified.error}")

        return RenderResult(
            backend=self.backend_name,
            output_path=str(resolved_out),
            encoder_used=used_encoder,
            fallback_used=fallback_used,
            duration_seconds=verified.duration_seconds or 0.0,
            render_time_seconds=render_elapsed,
            file_size_bytes=verified.file_size_bytes,
            width=verified.width or target_w,
            height=verified.height or target_h,
            video_codec=verified.video_codec,
            audio_codec=verified.audio_codec,
        )
