"""RAIN Footage Knowledge Index: SQLite persistence, hybrid semantic search, and explainable shot ranking."""

from __future__ import annotations

import math
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from rain.vision.schemas import (
    MediaIntelligenceReport,
    ObjectObservation,
    SceneAnalysis,
    SemanticDescription,
    SpeechSegment,
    TextObservation,
)

INDEX_SCHEMA_VERSION = 1


class FootageSearchQuery(BaseModel):
    """Structured query across analyzed project footage."""

    project_id: str
    query_text: str = ""
    min_quality_score: float = Field(default=0.0, ge=0.0, le=1.0)
    min_duration_seconds: float = Field(default=0.0, ge=0.0)
    max_duration_seconds: float | None = None
    require_speech: bool = False
    shot_scale: str | None = None
    limit: int = Field(default=10, ge=1, le=100)


class FootageSearchHit(BaseModel):
    """Timestamp-grounded search result pointing to a real asset and scene."""

    asset_id: str
    source_path: str
    scene_id: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    relevance_score: float
    quality_score: float
    shot_scale: str
    b_roll_suitability: float
    match_reasons: list[str] = Field(default_factory=list)


class ShotRankingPriorities(BaseModel):
    """Configurable genre/creative priorities for explainable shot selection."""

    genre: Literal["commercial", "documentary", "social_fast", "cinematic_broll"] = "commercial"
    relevance_weight: float = 0.35
    quality_weight: float = 0.25
    b_roll_weight: float = 0.20
    motion_smoothness_weight: float = 0.10
    duplicate_penalty: float = 0.25


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na > 0 and nb > 0 else 0.0


class FootageKnowledgeIndex:
    """Project-isolated SQLite knowledge index for analyzed footage."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path.resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
            ver = int(row["v"]) if row and row["v"] is not None else 0
            if ver < 1:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS media_reports (
                        report_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_id TEXT NOT NULL,
                        asset_id TEXT NOT NULL,
                        source_fingerprint TEXT NOT NULL,
                        is_current INTEGER NOT NULL DEFAULT 1,
                        report_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_reports_proj_asset ON media_reports(project_id, asset_id, is_current);
                    """
                )
                conn.execute(
                    "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                    (INDEX_SCHEMA_VERSION, datetime.now(timezone.utc).isoformat()),
                )

    def upsert_report(self, project_id: str, report: MediaIntelligenceReport) -> None:
        """Persist a new analysis version, marking prior versions for the same asset as historical."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE media_reports SET is_current = 0 WHERE project_id = ? AND asset_id = ? AND is_current = 1",
                (project_id, report.asset_id),
            )
            conn.execute(
                """
                INSERT INTO media_reports (project_id, asset_id, source_fingerprint, is_current, report_json, created_at)
                VALUES (?, ?, ?, 1, ?, ?)
                """,
                (project_id, report.asset_id, report.source_fingerprint, report.model_dump_json(), now),
            )

    def get_current_report(self, project_id: str, asset_id: str) -> MediaIntelligenceReport | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT report_json FROM media_reports WHERE project_id = ? AND asset_id = ? AND is_current = 1",
                (project_id, asset_id),
            ).fetchone()
        return MediaIntelligenceReport.model_validate_json(row["report_json"]) if row else None

    def get_report_history(self, project_id: str, asset_id: str) -> list[MediaIntelligenceReport]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT report_json FROM media_reports WHERE project_id = ? AND asset_id = ? ORDER BY report_id ASC",
                (project_id, asset_id),
            ).fetchall()
        return [MediaIntelligenceReport.model_validate_json(r["report_json"]) for r in rows]

    def list_project_reports(self, project_id: str) -> list[MediaIntelligenceReport]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT report_json FROM media_reports WHERE project_id = ? AND is_current = 1 ORDER BY report_id ASC",
                (project_id,),
            ).fetchall()
        return [MediaIntelligenceReport.model_validate_json(r["report_json"]) for r in rows]

    def invalidate_asset(self, project_id: str, asset_id: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE media_reports SET is_current = 0 WHERE project_id = ? AND asset_id = ? AND is_current = 1",
                (project_id, asset_id),
            )
            return cur.rowcount

    def delete_project_index(self, project_id: str) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM media_reports WHERE project_id = ?", (project_id,))
            return cur.rowcount

    def search(
        self,
        query: FootageSearchQuery,
        *,
        priorities: ShotRankingPriorities | None = None,
    ) -> list[FootageSearchHit]:
        """Hybrid search across metadata, quality, shots, objects, OCR, transcripts, and semantic descriptions."""
        reports = self.list_project_reports(query.project_id)
        q_tokens = {t for t in re.findall(r"[a-z0-9]+", query.query_text.lower()) if len(t) > 1}
        prio = priorities or ShotRankingPriorities()
        hits: list[FootageSearchHit] = []

        for rep in reports:
            if query.require_speech and (not rep.audio_summary or rep.audio_summary.speech_activity_ratio <= 0.05) and not rep.speech_segments:
                continue

            for sc in rep.scenes:
                q_score = sc.quality.overall_technical_score if sc.quality else (rep.quality_summary.overall_technical_score if rep.quality_summary else 0.5)
                if q_score < query.min_quality_score:
                    continue
                if sc.duration_seconds < query.min_duration_seconds:
                    continue
                if query.max_duration_seconds is not None and sc.duration_seconds > query.max_duration_seconds:
                    continue

                shot_scale = sc.shot.shot_scale if sc.shot else "unknown"
                if query.shot_scale and shot_scale != query.shot_scale:
                    continue

                b_roll = sc.shot.b_roll_suitability_score if sc.shot else 0.5

                # Build searchable text bag for this scene range
                bag_parts: list[str] = [
                    Path(rep.source_path).name,
                    shot_scale,
                    sc.boundary_type,
                    sc.shot.camera_movement if sc.shot else "",
                    sc.motion.motion_intensity if sc.motion else "",
                ]
                for obj in rep.objects:
                    if sc.start_seconds <= obj.timestamp_seconds <= sc.end_seconds:
                        bag_parts.append(obj.label)
                for txt in rep.text_observations:
                    if sc.start_seconds <= txt.timestamp_seconds <= sc.end_seconds:
                        bag_parts.append(txt.text)
                for seg in rep.speech_segments:
                    if seg.start_seconds <= sc.end_seconds and seg.end_seconds >= sc.start_seconds:
                        bag_parts.append(seg.text)
                for sem in rep.semantic_descriptions:
                    if sem.start_seconds <= sc.end_seconds and sem.end_seconds >= sc.start_seconds:
                        bag_parts.extend([sem.scene_description, *sem.visible_objects, sem.environment, sem.visual_style])

                # Quality / lighting keyword hints from deterministic measurements
                if q_score >= 0.7:
                    bag_parts.append("sharp clear good lighting")
                if sc.quality and sc.quality.exposure_score >= 0.7:
                    bag_parts.append("lighting well exposed")
                if rep.audio_summary and rep.audio_summary.speech_activity_ratio >= 0.2:
                    bag_parts.append("speech audio clear")

                hay_tokens = set(re.findall(r"[a-z0-9]+", " ".join(bag_parts).lower()))
                overlap = len(q_tokens & hay_tokens)
                rel_score = (overlap / len(q_tokens)) if q_tokens else 0.5
                if q_tokens and overlap == 0:
                    continue

                smoothness = 1.0 - min(1.0, (sc.motion.shake_score * 0.1) if sc.motion else 0.0)
                dup_pen = prio.duplicate_penalty if sc.is_duplicate_of_scene_id else 0.0
                final_score = round(
                    max(
                        0.0,
                        (prio.relevance_weight * rel_score)
                        + (prio.quality_weight * q_score)
                        + (prio.b_roll_weight * b_roll)
                        + (prio.motion_smoothness_weight * smoothness)
                        - dup_pen,
                    ),
                    4,
                )

                reasons = [
                    f"relevance={rel_score:.2f}",
                    f"quality={q_score:.2f}",
                    f"b_roll={b_roll:.2f}",
                ]
                if sc.is_duplicate_of_scene_id:
                    reasons.append("duplicate_scene_penalty_applied")

                hits.append(
                    FootageSearchHit(
                        asset_id=rep.asset_id,
                        source_path=rep.source_path,
                        scene_id=sc.scene_id,
                        start_seconds=sc.start_seconds,
                        end_seconds=sc.end_seconds,
                        duration_seconds=sc.duration_seconds,
                        relevance_score=final_score,
                        quality_score=q_score,
                        shot_scale=shot_scale,
                        b_roll_suitability=b_roll,
                        match_reasons=reasons,
                    )
                )

        hits.sort(key=lambda h: h.relevance_score, reverse=True)
        return hits[: query.limit]
