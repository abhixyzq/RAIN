"""DaVinci Resolve Free Interchange (OTIO + CMX 3600 EDL, no Resolve Studio required)."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from rain.core.security import atomic_write_text
from rain.timeline.models import Timeline
from rain.timeline.otio_adapter import export_otio_file


class ResolveInterchangeReport(BaseModel):
    """Documents Resolve Free interchange outputs and limitations."""

    otio_path: str
    edl_path: str
    limitations: list[str] = Field(default_factory=list)


def _sec_to_tc(sec: float, fps: float) -> str:
    total_frames = int(round(max(0.0, sec) * fps))
    fps_int = max(1, int(round(fps)))
    ff = total_frames % fps_int
    total_sec = total_frames // fps_int
    ss = total_sec % 60
    mm = (total_sec // 60) % 60
    hh = total_sec // 3600
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def export_cmx3600_edl(timeline: Timeline, output_path: Path) -> Path:
    """Export primary video track cuts to standard CMX 3600 EDL."""
    fps = timeline.frame_rate_float
    lines = [f"TITLE: {timeline.name}", "FCM: NON-DROP FRAME", ""]
    v_track = next((t for t in timeline.tracks if t.kind == "video"), None)
    if v_track:
        for idx, clip in enumerate(sorted(v_track.clips, key=lambda c: c.timeline_start.to_seconds()), start=1):
            src_in = _sec_to_tc(clip.source_in.to_seconds(), fps)
            src_out = _sec_to_tc(clip.source_out.to_seconds(), fps)
            rec_in = _sec_to_tc(clip.timeline_start.to_seconds(), fps)
            rec_out = _sec_to_tc(clip.timeline_end.to_seconds(), fps)
            reel = f"AX{idx:03d}"
            lines.append(f"{idx:03d}  {reel:<8} V     C        {src_in} {src_out} {rec_in} {rec_out}")
            lines.append(f"* FROM CLIP NAME: {clip.name}")
            lines.append(f"* SOURCE FILE: {clip.source_path}")
    return atomic_write_text(output_path.resolve(), "\n".join(lines) + "\n")


def export_for_davinci_resolve(timeline: Timeline, out_dir: Path) -> ResolveInterchangeReport:
    """Export OTIO + CMX 3600 EDL for DaVinci Resolve Free without requiring Studio scripting."""
    out_dir.mkdir(parents=True, exist_ok=True)
    otio_p = out_dir / f"{timeline.name.lower().replace(' ', '_')}.otio"
    edl_p = out_dir / f"{timeline.name.lower().replace(' ', '_')}.edl"
    export_otio_file(timeline, otio_p)
    export_cmx3600_edl(timeline, edl_p)
    return ResolveInterchangeReport(
        otio_path=str(otio_p.resolve()),
        edl_path=str(edl_p.resolve()),
        limitations=[
            "DaVinci Resolve Free imports OTIO/EDL timing and source references cleanly; "
            "RAIN-specific color grades, LUT paths, keyframes, and text overlays do not transfer automatically."
        ],
    )
