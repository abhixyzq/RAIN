"""Multi-Track Audio Mixing Engine with Bus Routing & Clipping Prevention."""

from __future__ import annotations

from pathlib import Path

from rain.audio.audio_effects import compile_audio_effect_filter, compile_volume_automation_expr
from rain.audio.schemas import AudioMixPlan
from rain.core.security import assert_not_source_media, validate_local_path
from rain.media.ffmpeg import FfmpegRunner


def render_audio_mix(
    plan: AudioMixPlan,
    output_path: Path | str,
    *,
    runner: FfmpegRunner | None = None,
) -> Path:
    """Mix multi-track audio clips with track gain, pan, mute/solo, automation, and limiter."""
    out_p = validate_local_path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    any_solo = any(t.solo for t in plan.tracks)
    active_tracks = [t for t in plan.tracks if not t.muted and (not any_solo or t.solo) and t.clips]
    if not active_tracks:
        raise ValueError("AudioMixPlan has no active unmuted audio clips to mix.")

    inputs: list[Path] = []
    filter_parts: list[str] = []
    mix_labels: list[str] = []
    all_sources: list[Path] = []

    idx = 0
    for tr in active_tracks:
        for clip in tr.clips:
            src = validate_local_path(clip.asset_path, must_exist=True)
            all_sources.append(src)
            inputs.append(src)
            chain: list[str] = [
                f"[{idx}:a]atrim=start=0:duration={clip.duration_sec:.3f}",
                "asetpts=PTS-STARTPTS",
                f"aresample={plan.sample_rate}",
                "aformat=channel_layouts=stereo",
            ]
            total_db = tr.gain_db + clip.gain_db
            if abs(total_db) > 0.05:
                chain.append(f"volume={total_db:.2f}dB")
            for eff in clip.effects:
                fstr = compile_audio_effect_filter(eff, clip_duration_sec=clip.duration_sec)
                if fstr:
                    chain.append(fstr)
            for auto in clip.automation:
                astr = compile_volume_automation_expr(auto)
                if astr:
                    chain.append(astr)
            delay_ms = int(round(clip.timeline_start_sec * 1000))
            if delay_ms > 0:
                chain.append(f"adelay={delay_ms}|{delay_ms}")
            lbl = f"[m{idx}]"
            filter_parts.append(",".join(chain) + lbl)
            mix_labels.append(lbl)
            idx += 1

    assert_not_source_media(out_p, all_sources)

    if len(mix_labels) == 1:
        filter_parts.append(f"{mix_labels[0]}alimiter=limit=0.96[aout]")
    else:
        filter_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=longest:normalize=0,alimiter=limit=0.96[aout]")

    cmd = ["-y"]
    for src in inputs:
        cmd.extend(["-i", str(src)])
    cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-ar", str(plan.sample_rate), str(out_p)])

    r = runner or FfmpegRunner()
    r.run_ffmpeg(cmd, output_path=out_p, timeout=120.0)
    return out_p
