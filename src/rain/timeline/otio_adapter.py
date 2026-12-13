"""OpenTimelineIO (OTIO) interchange adapter with round-trip validation."""

from __future__ import annotations

from pathlib import Path

import opentimelineio as otio
from pydantic import BaseModel, Field

from rain.core.security import atomic_write_text
from rain.timeline.models import Clip, Marker, RationalTime, Timeline, Track


class OtioConversionReport(BaseModel):
    """Documents warnings/limitations during OTIO export or import."""

    warnings: list[str] = Field(default_factory=list)
    tracks_converted: int = 0
    clips_converted: int = 0
    markers_converted: int = 0


def _to_otio_time(rt: RationalTime) -> otio.opentime.RationalTime:
    return otio.opentime.RationalTime(rt.value, rt.rate_num / rt.rate_den)


def _from_otio_time(ort: otio.opentime.RationalTime, rate_num: int, rate_den: int) -> RationalTime:
    sec = ort.to_seconds()
    return RationalTime.from_seconds(sec, rate_num=rate_num, rate_den=rate_den)


def timeline_to_otio(timeline: Timeline) -> tuple[otio.schema.Timeline, OtioConversionReport]:
    """Convert a RAIN canonical Timeline into an OpenTimelineIO Timeline."""
    report = OtioConversionReport()
    fps = timeline.frame_rate_float
    otio_tl = otio.schema.Timeline(
        name=timeline.name,
        global_start_time=otio.opentime.RationalTime(0, fps),
        metadata={
            "rain": {
                "id": timeline.id,
                "schema_version": timeline.schema_version,
                "frame_rate_num": timeline.frame_rate_num,
                "frame_rate_den": timeline.frame_rate_den,
                "width": timeline.width,
                "height": timeline.height,
            }
        },
    )

    for marker in timeline.markers:
        otio_tl.tracks.markers.append(
            otio.schema.Marker(
                name=marker.name,
                marked_range=otio.opentime.TimeRange(
                    start_time=_to_otio_time(marker.time),
                    duration=otio.opentime.RationalTime(1, fps),
                ),
                metadata={"rain_note": marker.note, "rain_color": marker.color},
            )
        )
        report.markers_converted += 1

    for track in sorted(timeline.tracks, key=lambda t: t.order):
        if track.kind in {"subtitle", "graphics"}:
            report.warnings.append(
                f"Track '{track.name}' ({track.kind}) mapped as OTIO Video track with rain_kind metadata."
            )
        otio_kind = (
            otio.schema.TrackKind.Audio
            if track.kind == "audio"
            else otio.schema.TrackKind.Video
        )
        otio_track = otio.schema.Track(
            name=track.name,
            kind=otio_kind,
            metadata={
                "rain": {
                    "id": track.id,
                    "kind": track.kind,
                    "visible": track.visible,
                    "muted": track.muted,
                    "locked": track.locked,
                }
            },
        )

        cursor = 0.0
        for clip in sorted(track.clips, key=lambda c: c.timeline_start.to_seconds()):
            clip_start = clip.timeline_start.to_seconds()
            if clip_start > cursor + 1e-4:
                gap_dur = clip_start - cursor
                otio_track.append(
                    otio.schema.Gap(
                        source_range=otio.opentime.TimeRange(
                            start_time=otio.opentime.RationalTime(0, fps),
                            duration=otio.opentime.RationalTime.from_seconds(gap_dur, fps),
                        )
                    )
                )
                cursor = clip_start

            if clip.effects or clip.speed != 1.0 or clip.reverse:
                report.warnings.append(
                    f"Clip '{clip.name}' custom speed/effects stored in OTIO metadata['rain']; external NLEs may ignore."
                )

            otio_clip = otio.schema.Clip(
                name=clip.name,
                media_reference=otio.schema.ExternalReference(target_url=clip.source_path),
                source_range=otio.opentime.TimeRange(
                    start_time=_to_otio_time(clip.source_in),
                    duration=_to_otio_time(clip.source_duration),
                ),
                metadata={
                    "rain": {
                        "id": clip.id,
                        "asset_id": clip.asset_id,
                        "speed": clip.speed,
                        "reverse": clip.reverse,
                        "opacity": clip.opacity,
                        "volume": clip.volume,
                    }
                },
            )
            otio_track.append(otio_clip)
            cursor = clip.timeline_end.to_seconds()
            report.clips_converted += 1

        otio_tl.tracks.append(otio_track)
        report.tracks_converted += 1

    return otio_tl, report


def otio_to_timeline(otio_tl: otio.schema.Timeline) -> Timeline:
    """Convert an OpenTimelineIO Timeline back into a RAIN canonical Timeline."""
    rain_meta = (otio_tl.metadata or {}).get("rain") or {}
    rate_num = int(rain_meta.get("frame_rate_num", 30))
    rate_den = int(rain_meta.get("frame_rate_den", 1))
    width = int(rain_meta.get("width", 1920))
    height = int(rain_meta.get("height", 1080))

    tracks: list[Track] = []
    for idx, otio_track in enumerate(otio_tl.tracks):
        t_meta = (otio_track.metadata or {}).get("rain") or {}
        kind = t_meta.get("kind") or ("audio" if otio_track.kind == otio.schema.TrackKind.Audio else "video")
        clips: list[Clip] = []
        cursor_sec = 0.0

        for item in otio_track:
            if isinstance(item, otio.schema.Gap):
                if item.source_range:
                    cursor_sec += item.source_range.duration.to_seconds()
                continue
            if isinstance(item, otio.schema.Clip):
                sr = item.source_range or otio.opentime.TimeRange(
                    otio.opentime.RationalTime(0, rate_num / rate_den),
                    otio.opentime.RationalTime(rate_num, rate_num / rate_den),
                )
                c_meta = (item.metadata or {}).get("rain") or {}
                src_url = ""
                if isinstance(item.media_reference, otio.schema.ExternalReference):
                    src_url = item.media_reference.target_url or ""

                s_in = _from_otio_time(sr.start_time, rate_num, rate_den)
                s_dur = _from_otio_time(sr.duration, rate_num, rate_den)
                s_out = s_in + s_dur
                t_start = RationalTime.from_seconds(cursor_sec, rate_num, rate_den)

                clip = Clip(
                    name=item.name or "Clip",
                    asset_id=c_meta.get("asset_id"),
                    source_path=src_url,
                    source_in=s_in,
                    source_out=s_out,
                    timeline_start=t_start,
                    speed=float(c_meta.get("speed", 1.0)),
                    reverse=bool(c_meta.get("reverse", False)),
                    opacity=float(c_meta.get("opacity", 1.0)),
                    volume=float(c_meta.get("volume", 1.0)),
                )
                clips.append(clip)
                cursor_sec = clip.timeline_end.to_seconds()

        tracks.append(
            Track(
                name=otio_track.name or f"Track {idx + 1}",
                kind=kind,
                order=idx,
                visible=bool(t_meta.get("visible", True)),
                muted=bool(t_meta.get("muted", False)),
                locked=bool(t_meta.get("locked", False)),
                clips=clips,
            )
        )

    markers: list[Marker] = []
    for m in getattr(otio_tl.tracks, "markers", []):
        m_meta = m.metadata or {}
        markers.append(
            Marker(
                name=m.name or "Marker",
                time=_from_otio_time(m.marked_range.start_time, rate_num, rate_den),
                color=str(m_meta.get("rain_color", "blue")),
                note=str(m_meta.get("rain_note", "")),
            )
        )

    return Timeline(
        name=otio_tl.name or "Imported Timeline",
        frame_rate_num=rate_num,
        frame_rate_den=rate_den,
        width=width,
        height=height,
        tracks=tracks,
        markers=markers,
    )


def export_otio_file(timeline: Timeline, output_path: Path) -> OtioConversionReport:
    """Serialize a RAIN Timeline to an `.otio` file atomically."""
    otio_tl, report = timeline_to_otio(timeline)
    serialized = otio.adapters.write_to_string(otio_tl, adapter_name="otio_json")
    atomic_write_text(output_path.resolve(), serialized)
    return report


def import_otio_file(input_path: Path) -> Timeline:
    """Load an `.otio` file into a RAIN Timeline."""
    otio_tl = otio.adapters.read_from_file(str(input_path.resolve()))
    return otio_to_timeline(otio_tl)
