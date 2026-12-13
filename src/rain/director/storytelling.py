"""Autonomous Visual Storytelling & Intelligent Shot Composition grounded in real footage."""

from __future__ import annotations

from pydantic import BaseModel, Field

from rain.director.schemas import CreativeBrief
from rain.timeline.models import Project
from rain.vision.footage_index import FootageKnowledgeIndex, FootageSearchHit, FootageSearchQuery, ShotRankingPriorities


class SelectedShot(BaseModel):
    """Single selected shot with narrative role and selection explanation."""

    narrative_role: str
    hit: FootageSearchHit
    selection_reason: str


def compose_story_shots(
    brief: CreativeBrief,
    project: Project,
    index: FootageKnowledgeIndex,
    *,
    priorities: ShotRankingPriorities | None = None,
) -> tuple[list[SelectedShot], list[str]]:
    """Retrieve and sequence real project shots into a coherent narrative without inventing footage."""
    disclosures: list[str] = []
    reports = index.list_project_reports(project.id)
    has_semantic = any(bool(r.semantic_descriptions) for r in reports)
    if not has_semantic:
        disclosures.append(
            "Semantic visual descriptions are unavailable (external media upload disabled); "
            "shot selection relies on deterministic quality, motion, composition, and metadata."
        )

    prio = priorities or ShotRankingPriorities(
        genre="commercial" if "ad" in brief.genre else "cinematic_broll"
    )
    candidates = index.search(FootageSearchQuery(project_id=project.id, query_text="", limit=50), priorities=prio)

    # Fallback to project media_references if FootageKnowledgeIndex has no reports yet
    if not candidates:
        for idx, ref in enumerate(m for m in project.media_references if m.media_type == "video"):
            dur = ref.duration_seconds or 1.0
            candidates.append(
                FootageSearchHit(
                    asset_id=ref.asset_id,
                    source_path=ref.file_path,
                    scene_id=f"unindexed-{idx}",
                    start_seconds=0.0,
                    end_seconds=dur,
                    duration_seconds=dur,
                    relevance_score=0.5,
                    quality_score=0.5,
                    shot_scale="unknown",
                    b_roll_suitability=0.5,
                    match_reasons=["Fallback to unanalyzed MediaReference"],
                )
            )

    if not candidates:
        return [], disclosures

    # Prevent unnecessary repetition: pick distinct assets/scenes first
    selected: list[SelectedShot] = []
    used_assets: set[str] = set()
    used_scenes: set[str] = set()
    total_dur = 0.0
    target_dur = brief.target_duration_seconds

    ordered_pool = sorted(candidates, key=lambda h: (h.asset_id in used_assets, -h.relevance_score))
    roles = ["opening_hook", "supporting_action", "detail_broll", "narrative_progression", "closing_shot"]

    for hit in ordered_pool:
        if hit.scene_id in used_scenes:
            continue
        if hit.asset_id in used_assets and len(used_assets) < len({c.asset_id for c in candidates}):
            continue
        role = roles[min(len(selected), len(roles) - 1)]
        selected.append(
            SelectedShot(
                narrative_role=role,
                hit=hit,
                selection_reason=(
                    f"Selected for '{role}' (score={hit.relevance_score}, quality={hit.quality_score}, "
                    f"b_roll={hit.b_roll_suitability}, reasons={hit.match_reasons})."
                ),
            )
        )
        used_assets.add(hit.asset_id)
        used_scenes.add(hit.scene_id)
        total_dur += hit.duration_seconds
        if target_dur and total_dur >= target_dur:
            break

    if len(selected) >= 2:
        selected[-1].narrative_role = "closing_shot"

    return selected, disclosures
