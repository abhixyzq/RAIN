"""Project-Isolated SQLite Cache for Visual Detections, Tracks, Masks, Depth, and OCR."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rain.core.security import validate_local_path


class VisualCache:
    """Persistent SQLite cache keyed by (project_id, asset_id, content_sha256, task_type, model_version)."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = validate_local_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS visual_cache (
                    project_id TEXT NOT NULL,
                    asset_id TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    task_type TEXT NOT NULL,
                    model_version TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (project_id, asset_id, task_type, model_version)
                )
                """
            )
            conn.commit()

    def put(
        self,
        *,
        project_id: str,
        asset_id: str,
        content_sha256: str,
        task_type: str,
        model_version: str,
        payload: Any,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        data = json.dumps(payload, default=str)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO visual_cache (project_id, asset_id, content_sha256, task_type, model_version, payload_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id, asset_id, task_type, model_version)
                DO UPDATE SET content_sha256=excluded.content_sha256, payload_json=excluded.payload_json, updated_at=excluded.updated_at
                """,
                (project_id, asset_id, content_sha256, task_type, model_version, data, now),
            )
            conn.commit()

    def get(
        self,
        *,
        project_id: str,
        asset_id: str,
        content_sha256: str,
        task_type: str,
        model_version: str,
    ) -> Any | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT content_sha256, payload_json FROM visual_cache
                WHERE project_id=? AND asset_id=? AND task_type=? AND model_version=?
                """,
                (project_id, asset_id, task_type, model_version),
            ).fetchone()
        if row is None or row[0] != content_sha256:
            return None
        return json.loads(row[1])

    def status(self, project_id: str | None = None) -> dict[str, Any]:
        with self._connect() as conn:
            if project_id:
                cnt = conn.execute("SELECT COUNT(*) FROM visual_cache WHERE project_id=?", (project_id,)).fetchone()[0]
            else:
                cnt = conn.execute("SELECT COUNT(*) FROM visual_cache").fetchone()[0]
        size_bytes = self.db_path.stat().st_size if self.db_path.is_file() else 0
        return {"db_path": str(self.db_path), "entry_count": int(cnt), "size_bytes": int(size_bytes)}
