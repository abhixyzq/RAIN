"""Upgraded FFmpeg rendering backend supporting Phase 06 effects, xfade transitions, compositing, and QSV fallback."""

from __future__ import annotations

import time
from pathlib import Path

from rain.core.logging import get_logger
from rain.core.security import assert_not_source_media, validate_local_path
from rain.edit.compositing import FramingSpec, build_framing_filters, build_pip_overlay_filter
from rain.edit.effect_graph import compile_clip_audio_filters, compile_clip_video_filters
from rain.edit.time_remap import build_audio_time_filters, build_video_time_filters
from rain.edit.transitions import resolve_xfade_name, validate_transition_handles
from rain.media.ffmpeg import FfmpegExecutionError, FfmpegRunner
from rain.media.hwaccel import test_hardware_acceleration
from rain.media.scanner import inspect_media_file
from rain.render.base import RenderBackend, RenderResult, UnsupportedRenderOperationError
from rain.timeline.models import PHASE_06_EXECUTABLE_EFFECTS, Clip, Project, Timeline, Transition
from rain.timeline.operations import TimelineValidationError, validate_timeline

logger = get_logger("render.ffmpeg")


class FfmpegRenderBackend(RenderBackend):
    """Render canonical RAIN timelines with Phase 06 effects, transitions, and multi-layer compositing."""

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
            if t.kind in {"video", "graphics"} and t.visible
            for c in t.clips
        ]
        if not video_clips:
            errors.append("Timeline has no visible video clips to render.")

        for track in timeline.tracks:
            for clip in track.clips:
                for eff in clip.effects:
                    if eff.enabled and eff.effect_type not in PHASE_06_EXECUTABLE_EFFECTS:
                        errors.append(
                            f"Unsupported effect '{eff.effect_type}' on clip '{clip.name}' for FFmpeg renderer."
                        )
        return errors

    def render(self, project: Project, output_path: Path) -> RenderResult:
        timeline = project.get_active_timeline()
        errors = self.validate_for_render(timeline)
        if errors:
            if any("Unsupported effect" in e for e in errors):
                raise UnsupportedRenderOperationError("; ".join(errors))
            raise TimelineValidationError("; ".join(errors))

        resolved_out = validate_local_path(output_path)
        resolved_out.parent.mkdir(parents=True, exist_ok=True)
        all_sources = [Path(c.source_path) for t in timeline.tracks for c in t.clips]
        assert_not_source_media(resolved_out, all_sources)

        out_cfg = project.output_settings
        target_w, target_h = out_cfg.width, out_cfg.height
        target_fps = f"{out_cfg.frame_rate_num}/{out_cfg.frame_rate_den}"

        video_tracks = sorted(
            [t for t in timeline.tracks if t.kind in {"video", "graphics"} and t.visible and t.clips],
            key=lambda t: t.order,
        )
        primary_track = video_tracks[0]
        overlay_tracks = video_tracks[1:]

        any_solo = any(t.solo for t in timeline.tracks if t.kind == "audio")
        audio_tracks = [
            t for t in timeline.tracks
            if t.kind == "audio" and not t.muted and (not any_solo or t.solo)
        ]

        # Probe unique inputs
        input_paths: list[Path] = []
        input_index_by_key: dict[str, int] = {}
        has_audio_map: dict[str, bool] = {}

        all_clips = [c for t in [*video_tracks, *audio_tracks] for c in t.clips]
        for clip in all_clips:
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
        a_mix_labels: list[str] = []

        # 1. Build primary video track clips
        p_clips = sorted(primary_track.clips, key=lambda c: c.timeline_start.to_seconds())
        p_v_labels: list[str] = []
        p_a_labels: list[str] = []
        clip_durs: list[float] = []

        for idx, clip in enumerate(p_clips):
            src_key = str(Path(clip.source_path).resolve())
            in_idx = input_index_by_key[src_key]
            s_in, s_out = clip.source_in.to_seconds(), clip.source_out.to_seconds()
            clip_dur = clip.timeline_duration.to_seconds()
            clip_durs.append(clip_dur)

            freeze_dur = 0.0
            for eff in clip.effects:
                if eff.enabled and eff.effect_type == "freeze_frame":
                    freeze_dur += float(eff.parameters.get("duration", 1.0))

            v_chain = [f"[{in_idx}:v]trim=start={s_in:.4f}:end={s_out:.4f}", "setpts=PTS-STARTPTS"]
            v_chain.extend(build_video_time_filters(speed=clip.speed, reverse=clip.reverse, freeze_end_seconds=freeze_dur))
            v_chain.extend(build_framing_filters(FramingSpec(target_width=target_w, target_height=target_h, mode="fit")))
            v_chain.extend([f"fps={target_fps}", "format=yuv420p"])
            v_chain.extend(
                compile_clip_video_filters(
                    clip, target_w=target_w, target_h=target_h, clip_duration_seconds=clip_dur, fps_str=target_fps
                )
            )
            v_chain.append("format=yuv420p")

            v_lbl = f"[pv{idx}]"
            filter_parts.append(",".join(v_chain) + v_lbl)
            p_v_labels.append(v_lbl)

            if has_audio_map.get(src_key, False) and clip.volume > 0 and not primary_track.muted:
                a_chain = [f"[{in_idx}:a]atrim=start={s_in:.4f}:end={s_out:.4f}", "asetpts=PTS-STARTPTS"]
                a_chain.extend(build_audio_time_filters(speed=clip.speed, reverse=clip.reverse))
                a_chain.append(f"volume={clip.volume:.3f}")
                a_chain.extend(compile_clip_audio_filters(clip, clip_duration_seconds=clip_dur))
                a_lbl = f"[pa{idx}]"
                filter_parts.append(",".join(a_chain) + a_lbl)
                p_a_labels.append(a_lbl)

        # 2. Compose primary track with transitions (`xfade`) or sequential concat
        tr_by_pair: dict[tuple[str, str], Transition] = {
            (tr.outgoing_clip_id, tr.incoming_clip_id): tr for tr in primary_track.transitions
        }
        if len(p_v_labels) == 1:
            filter_parts.append(f"{p_v_labels[0]}copy[vbase]")
            if p_a_labels:
                filter_parts.append(f"{p_a_labels[0]}acopy[pa_base]")
                a_mix_labels.append("[pa_base]")
        elif tr_by_pair:
            cur_v = p_v_labels[0]
            cur_dur = clip_durs[0]
            for i in range(1, len(p_clips)):
                prev_c, cur_c = p_clips[i - 1], p_clips[i]
                tr = tr_by_pair.get((prev_c.id, cur_c.id))
                if tr is not None:
                    tr_dur = tr.duration.to_seconds()
                    h_errs = validate_transition_handles(prev_c, cur_c, tr_dur)
                    if h_errs:
                        raise TimelineValidationError("; ".join(h_errs))
                    xf_name = resolve_xfade_name(tr)
                    offset = max(0.0, cur_dur - tr_dur)
                    nxt_lbl = f"[vx{i}]"
                    filter_parts.append(
                        f"{cur_v}{p_v_labels[i]}xfade=transition={xf_name}:duration={tr_dur:.3f}:offset={offset:.3f}{nxt_lbl}"
                    )
                    cur_v = nxt_lbl
                    cur_dur = offset + clip_durs[i]
                else:
                    nxt_lbl = f"[vc{i}]"
                    filter_parts.append(f"{cur_v}{p_v_labels[i]}concat=n=2:v=1:a=0{nxt_lbl}")
                    cur_v = nxt_lbl
                    cur_dur += clip_durs[i]
            filter_parts.append(f"{cur_v}copy[vbase]")

            if len(p_a_labels) == len(p_clips):
                cur_a = p_a_labels[0]
                for i in range(1, len(p_clips)):
                    tr = tr_by_pair.get((p_clips[i - 1].id, p_clips[i].id))
                    nxt_a = f"[ax{i}]"
                    if tr is not None:
                        tr_dur = tr.duration.to_seconds()
                        filter_parts.append(f"{cur_a}{p_a_labels[i]}acrossfade=d={tr_dur:.3f}{nxt_a}")
                    else:
                        filter_parts.append(f"{cur_a}{p_a_labels[i]}concat=n=2:v=0:a=1{nxt_a}")
                    cur_a = nxt_a
                filter_parts.append(f"{cur_a}acopy[pa_base]")
                a_mix_labels.append("[pa_base]")
            else:
                a_mix_labels.extend(p_a_labels)
        else:
            filter_parts.append(f"{''.join(p_v_labels)}concat=n={len(p_v_labels)}:v=1:a=0[vbase]")
            if p_a_labels:
                for idx, lbl in enumerate(p_a_labels):
                    delay_ms = int(round(p_clips[idx].timeline_start.to_seconds() * 1000))
                    d_lbl = f"[pad{idx}]"
                    filter_parts.append(f"{lbl}adelay={delay_ms}|{delay_ms}{d_lbl}")
                    a_mix_labels.append(d_lbl)

        # 3. Composite additional video/graphics overlay tracks (PiP / overlays)
        cur_top = "[vbase]"
        ov_counter = 0
        for otrack in overlay_tracks:
            for oclip in sorted(otrack.clips, key=lambda c: c.timeline_start.to_seconds()):
                src_key = str(Path(oclip.source_path).resolve())
                in_idx = input_index_by_key[src_key]
                s_in, s_out = oclip.source_in.to_seconds(), oclip.source_out.to_seconds()
                t_start, t_end = oclip.timeline_start.to_seconds(), oclip.timeline_end.to_seconds()
                pip_w = max(64, int(round(target_w * 0.28 * oclip.transform.scale_x)))
                prep, combine = build_pip_overlay_filter(pip_width=pip_w, opacity=oclip.opacity)
                ov_in_lbl = f"[ov_s{ov_counter}]"
                ov_out_lbl = f"[ov_c{ov_counter}]"
                filter_parts.append(
                    f"[{in_idx}:v]trim=start={s_in:.4f}:end={s_out:.4f},setpts=PTS-STARTPTS+{t_start:.3f}/TB,{prep}{ov_in_lbl}"
                )
                filter_parts.append(
                    f"{cur_top}{ov_in_lbl}{combine}:enable='between(t,{t_start:.3f},{t_end:.3f})':eof_action=pass{ov_out_lbl}"
                )
                cur_top = ov_out_lbl
                ov_counter += 1
        filter_parts.append(f"{cur_top}format=yuv420p[vout]")

        # 4. Dedicated audio tracks
        a_idx = 0
        for atrack in audio_tracks:
            for clip in sorted(atrack.clips, key=lambda c: c.timeline_start.to_seconds()):
                src_key = str(Path(clip.source_path).resolve())
                if not has_audio_map.get(src_key, False) or clip.volume <= 0:
                    continue
                in_idx = input_index_by_key[src_key]
                s_in, s_out = clip.source_in.to_seconds(), clip.source_out.to_seconds()
                clip_dur = clip.timeline_duration.to_seconds()
                delay_ms = int(round(clip.timeline_start.to_seconds() * 1000))
                a_chain = [f"[{in_idx}:a]atrim=start={s_in:.4f}:end={s_out:.4f}", "asetpts=PTS-STARTPTS"]
                a_chain.extend(build_audio_time_filters(speed=clip.speed, reverse=clip.reverse))
                a_chain.append(f"volume={clip.volume:.3f}")
                a_chain.extend(compile_clip_audio_filters(clip, clip_duration_seconds=clip_dur))
                a_chain.append(f"adelay={delay_ms}|{delay_ms}")
                lbl = f"[aa{a_idx}]"
                filter_parts.append(",".join(a_chain) + lbl)
                a_mix_labels.append(lbl)
                a_idx += 1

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
