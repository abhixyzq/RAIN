"""Professional Storyboard Engine with JSON, Markdown, and local HTML exporters."""

from __future__ import annotations

import html
from pathlib import Path

from rain.core.security import atomic_write_text
from rain.director.schemas import CreativeBrief, Storyboard, StoryboardScene
from rain.director.storytelling import SelectedShot
from rain.timeline.models import Project
from rain.vision.footage_index import FootageKnowledgeIndex


def build_storyboard(
    brief: CreativeBrief,
    project: Project,
    shots: list[SelectedShot],
    index: FootageKnowledgeIndex,
    *,
    disclosures: list[str] | None = None,
) -> Storyboard:
    """Build a grounded Storyboard referencing real asset IDs, timestamps, and thumbnails."""
    scenes: list[StoryboardScene] = []
    cursor = 0.0

    for idx, shot in enumerate(shots, start=1):
        h = shot.hit
        rep = index.get_current_report(project.id, h.asset_id)
        thumb = None
        if rep:
            for sc in rep.scenes:
                if sc.scene_id == h.scene_id and sc.representative_frame_path:
                    thumb = sc.representative_frame_path
                    break
            if not thumb and rep.frames:
                thumb = rep.frames[0].frame_path

        dur = h.duration_seconds
        sb_scene = StoryboardScene(
            scene_id=f"SB-{idx:02d}",
            narrative_objective=shot.narrative_role.replace("_", " ").title(),
            source_asset_id=h.asset_id,
            source_start_seconds=round(h.start_seconds, 3),
            source_end_seconds=round(h.end_seconds, 3),
            timeline_start_seconds=round(cursor, 3),
            timeline_end_seconds=round(cursor + dur, 3),
            shot_description=shot.selection_reason,
            visual_direction=f"{brief.visual_style} framing ({h.shot_scale})",
            camera_framing=h.shot_scale,
            audio_direction=brief.music_preference or "Balanced project audio with fade-in/out",
            transition_requirement=brief.transition_preference or "cut",
            effect_requirements=list(brief.unsupported_requirements),
            required_capabilities=["ffmpeg_render", *brief.unsupported_requirements],
            thumbnail_path=thumb,
            confidence=0.85 if rep else 0.5,
            uncertainty_notes="" if rep else "Asset has not been analyzed by rain.vision yet.",
        )
        scenes.append(sb_scene)
        cursor += dur

    return Storyboard(
        project_id=project.id,
        title=f"{project.name} — Storyboard",
        total_duration_seconds=round(cursor, 3),
        scenes=scenes,
        semantic_disclosure=" ".join(disclosures or []),
    )


def export_storyboard_markdown(sb: Storyboard, output_path: Path) -> Path:
    lines = [
        f"# {sb.title}",
        f"- **Project ID:** `{sb.project_id}`",
        f"- **Total Duration:** `{sb.total_duration_seconds}s`",
        f"- **Scenes:** {len(sb.scenes)}",
    ]
    if sb.semantic_disclosure:
        lines.append(f"- **Disclosure:** {sb.semantic_disclosure}")
    lines.append("")
    for sc in sb.scenes:
        lines.extend(
            [
                f"## {sc.scene_id}: {sc.narrative_objective}",
                f"- **Asset:** `{sc.source_asset_id}` (`{sc.source_start_seconds}s -> {sc.source_end_seconds}s`)",
                f"- **Timeline:** `{sc.timeline_start_seconds}s -> {sc.timeline_end_seconds}s`",
                f"- **Framing:** {sc.camera_framing} | **Transition:** {sc.transition_requirement}",
                f"- **Thumbnail:** `{sc.thumbnail_path or 'N/A'}`",
                f"- **Notes:** {sc.shot_description}",
                "",
            ]
        )
    return atomic_write_text(output_path.resolve(), "\n".join(lines))


def export_storyboard_html(sb: Storyboard, output_path: Path) -> Path:
    cards: list[str] = []
    for sc in sb.scenes:
        img_html = (
            f'<img src="file:///{html.escape(sc.thumbnail_path.replace(chr(92), "/"))}" style="max-width:240px;border-radius:6px;" />'
            if sc.thumbnail_path
            else "<em>No thumbnail</em>"
        )
        cards.append(
            f"<div style='border:1px solid #ccc;padding:12px;margin:10px 0;border-radius:8px;'>"
            f"<h3>{html.escape(sc.scene_id)} — {html.escape(sc.narrative_objective)}</h3>"
            f"{img_html}"
            f"<p><strong>Asset:</strong> <code>{html.escape(sc.source_asset_id)}</code> "
            f"({sc.source_start_seconds}s–{sc.source_end_seconds}s) &rarr; "
            f"Timeline ({sc.timeline_start_seconds}s–{sc.timeline_end_seconds}s)</p>"
            f"<p>{html.escape(sc.shot_description)}</p></div>"
        )
    doc = (
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{html.escape(sb.title)}</title></head>"
        f"<body style='font-family:sans-serif;max-width:900px;margin:2rem auto;'>"
        f"<h1>{html.escape(sb.title)}</h1>"
        f"<p>Total Duration: {sb.total_duration_seconds}s | {html.escape(sb.semantic_disclosure)}</p>"
        f"{''.join(cards)}</body></html>"
    )
    return atomic_write_text(output_path.resolve(), doc)
