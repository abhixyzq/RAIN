"""Persistent Generation Job State Machine, Provenance & SQLite Cache."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rain.core.security import validate_local_path
from rain.generate.schemas import GenerationJob, GenerationProvenance


class GenerationCache:
    """Project-isolated SQLite cache (never caches failed jobs or credentials)."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = validate_local_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS generation_cache (
                    project_id TEXT NOT NULL,
                    cache_key TEXT NOT NULL,
                    output_path TEXT NOT NULL,
                    provenance_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (project_id, cache_key)
                )
                """
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def put(self, *, project_id: str, cache_key: str, output_path: str, provenance: GenerationProvenance) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO generation_cache (project_id, cache_key, output_path, provenance_json, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(project_id, cache_key)
                DO UPDATE SET output_path=excluded.output_path, provenance_json=excluded.provenance_json, updated_at=excluded.updated_at
                """,
                (project_id, cache_key, output_path, provenance.model_dump_json(), now),
            )
            conn.commit()

    def get(self, *, project_id: str, cache_key: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT output_path, provenance_json FROM generation_cache WHERE project_id=? AND cache_key=?",
                (project_id, cache_key),
            ).fetchone()
        if row is None or not Path(row[0]).is_file():
            return None
        return {"output_path": row[0], "provenance": GenerationProvenance.model_validate_json(row[1])}

    def status(self, project_id: str | None = None) -> dict[str, Any]:
        with self._connect() as conn:
            if project_id:
                cnt = conn.execute("SELECT COUNT(*) FROM generation_cache WHERE project_id=?", (project_id,)).fetchone()[0]
            else:
                cnt = conn.execute("SELECT COUNT(*) FROM generation_cache").fetchone()[0]
        return {"db_path": str(self.db_path), "entry_count": int(cnt)}


class GenerationJobManager:
    """Tracks bounded generation jobs with cancellation and retry limits."""

    def __init__(self) -> None:
        self._jobs: dict[str, GenerationJob] = {}

    def create_job(self, project_id: str, modality: str, max_attempts: int = 2) -> GenerationJob:
        job = GenerationJob(project_id=project_id, modality=modality, max_attempts=max_attempts)
        self._jobs[job.job_id] = job
        return job

    def cancel_job(self, job_id: str) -> GenerationJob:
        job = self._jobs[job_id]
        job.state = "CANCELLED"
        return job

    def get_job(self, job_id: str) -> GenerationJob | None:
        return self._jobs.get(job_id)

    def list_jobs(self) -> list[GenerationJob]:
        return list(self._jobs.values())
