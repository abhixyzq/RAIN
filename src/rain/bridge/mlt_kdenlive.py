"""Pure-Python MLT XML / Kdenlive project exporter with honest verification status."""

from __future__ import annotations

import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from pydantic import BaseModel, Field

from rain.core.security import atomic_write_text
from rain.timeline.models import Timeline


class MltExportReport(BaseModel):
    """Documents MLT/Kdenlive XML export and runtime verification status."""

    output_path: str
    melt_installed: bool
    kdenlive_installed: bool
    live_render_verified: bool = False
    warnings: list[str] = Field(default_factory=list)


def export_mlt_kdenlive_xml(timeline: Timeline, output_path: Path) -> MltExportReport:
    """Export canonical Timeline to standard MLT XML (`.mlt` / `.kdenlive`)."""
    root = ET.Element("mlt", attrib={"LC_NUMERIC": "C", "version": "7.0.0", "title": timeline.name})
    ET.SubElement(
        root,
        "profile",
        attrib={
            "width": str(timeline.width),
            "height": str(timeline.height),
            "frame_rate_num": str(timeline.frame_rate_num),
            "frame_rate_den": str(timeline.frame_rate_den),
            "progressive": "1",
        },
    )

    warnings: list[str] = []
    tractor = ET.SubElement(root, "tractor", attrib={"id": "tractor0"})

    for t_idx, track in enumerate(sorted(timeline.tracks, key=lambda t: t.order)):
        pl_id = f"playlist_{t_idx}"
        playlist = ET.SubElement(root, "playlist", attrib={"id": pl_id})
        for c_idx, clip in enumerate(sorted(track.clips, key=lambda c: c.timeline_start.to_seconds())):
            prod_id = f"producer_{t_idx}_{c_idx}"
            prod = ET.SubElement(root, "producer", attrib={"id": prod_id})
            ET.SubElement(prod, "property", attrib={"name": "resource"}).text = clip.source_path
            ET.SubElement(
                playlist,
                "entry",
                attrib={
                    "producer": prod_id,
                    "in": str(clip.source_in.value),
                    "out": str(max(clip.source_in.value, clip.source_out.value - 1)),
                },
            )
            if clip.effects:
                warnings.append(f"Clip '{clip.name}' RAIN effects are not translated to MLT filter XML.")
        ET.SubElement(tractor, "track", attrib={"producer": pl_id})

    xml_str = ET.tostring(root, encoding="unicode")
    atomic_write_text(output_path.resolve(), '<?xml version="1.0" encoding="utf-8"?>\n' + xml_str)

    melt_ok = shutil.which("melt") is not None
    kden_ok = shutil.which("kdenlive") is not None
    if not melt_ok and not kden_ok:
        warnings.append("Neither `melt` nor `kdenlive` is installed on host; live Kdenlive/MLT rendering is UNVERIFIED.")

    return MltExportReport(
        output_path=str(output_path.resolve()),
        melt_installed=melt_ok,
        kdenlive_installed=kden_ok,
        live_render_verified=False,
        warnings=warnings,
    )
