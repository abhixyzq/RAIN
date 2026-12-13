"""Professional Subtitle Engine (SRT, VTT, ASS, JSON, Quality Checks & FFmpeg Burn-In)."""

from __future__ import annotations

import json
from pathlib import Path

from rain.core.security import assert_not_source_media, validate_local_path
from rain.media.ffmpeg import FfmpegRunner
from rain.voice.schemas import SubtitleSegment


def _fmt_srt_time(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _fmt_vtt_time(sec: float) -> str:
    return _fmt_srt_time(sec).replace(",", ".")


def validate_subtitles(segments: list[SubtitleSegment], *, max_cps: float = 22.0, max_line_chars: int = 48) -> list[str]:
    """Check for overlapping timestamps, excessive reading speed, empty text, or long lines."""
    issues: list[str] = []
    ordered = sorted(segments, key=lambda s: s.start_sec)
    for i, seg in enumerate(ordered):
        txt = seg.text.strip()
        if not txt:
            issues.append(f"Cue {seg.index}: empty text.")
        dur = seg.end_sec - seg.start_sec
        cps = len(txt) / max(0.05, dur)
        if cps > max_cps:
            issues.append(f"Cue {seg.index}: high reading speed ({cps:.1f} chars/sec > {max_cps}).")
        for line in txt.splitlines():
            if len(line) > max_line_chars:
                issues.append(f"Cue {seg.index}: line exceeds {max_line_chars} chars ({len(line)}).")
        if i > 0 and seg.start_sec < ordered[i - 1].end_sec:
            issues.append(f"Cue {seg.index}: overlaps previous cue {ordered[i - 1].index}.")
    return issues


def export_subtitles(segments: list[SubtitleSegment], output_path: Path | str, *, fmt: str = "srt") -> Path:
    """Export SubtitleSegments to `srt`, `vtt`, `ass`, or `json` (UTF-8 for Hindi Unicode)."""
    out = validate_local_path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(segments, key=lambda s: s.start_sec)

    if fmt == "srt":
        lines = []
        for idx, s in enumerate(ordered, start=1):
            lines.append(f"{idx}\n{_fmt_srt_time(s.start_sec)} --> {_fmt_srt_time(s.end_sec)}\n{s.text}\n")
        out.write_text("\n".join(lines), encoding="utf-8")
    elif fmt == "vtt":
        lines = ["WEBVTT\n"]
        for s in ordered:
            lines.append(f"{_fmt_vtt_time(s.start_sec)} --> {_fmt_vtt_time(s.end_sec)}\n{s.text}\n")
        out.write_text("\n".join(lines), encoding="utf-8")
    elif fmt == "ass":
        header = (
            "[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, BackColour, Bold, Alignment, MarginV\n"
            "Style: Default,Nirmala UI,52,&H00FFFFFF,&H80000000,-1,2,60\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Text\n"
        )
        def _ass_t(sec: float) -> str:
            cs = int(round(max(0.0, sec) * 100))
            h, rem = divmod(cs, 360000)
            m, rem = divmod(rem, 6000)
            s, cs = divmod(rem, 100)
            return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

        ev = [f"Dialogue: 0,{_ass_t(s.start_sec)},{_ass_t(s.end_sec)},Default,{s.text.replace(chr(10), ' ')}" for s in ordered]
        out.write_text(header + "\n".join(ev) + "\n", encoding="utf-8")
    elif fmt == "json":
        out.write_text(json.dumps([s.model_dump() for s in ordered], indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        raise ValueError(f"Unsupported subtitle format: {fmt}")
    return out


def burn_subtitles_ffmpeg(
    video_path: Path | str,
    subtitle_path: Path | str,
    output_path: Path | str,
    *,
    runner: FfmpegRunner | None = None,
) -> Path:
    """Burn an SRT/ASS subtitle file into video via FFmpeg `subtitles` filter."""
    vp = validate_local_path(video_path, must_exist=True)
    sp = validate_local_path(subtitle_path, must_exist=True)
    op = validate_local_path(output_path)
    op.parent.mkdir(parents=True, exist_ok=True)
    assert_not_source_media(op, [vp, sp])

    esc_sp = str(sp).replace("\\", "/").replace(":", r"\:")
    r = runner or FfmpegRunner()
    r.run_ffmpeg(
        ["-y", "-i", str(vp), "-vf", f"subtitles='{esc_sp}'", "-c:v", "libx264", "-preset", "fast", "-c:a", "copy", str(op)],
        output_path=op,
        timeout=90.0,
    )
    return op
