"""Project-Isolated SQLite Motion Cache."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rain.core.security import validate_local_path


class MotionCache:
    """Persistent SQLite cache keyed by (project_id, comp_id, spec_hash)."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = validate_local_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS motion_cache (
                    project_id TEXT NOT NULL,
                    comp_id TEXT NOT NULL,
                    spec_hash TEXT NOT NULL,
                    output_path TEXT NOT NULL,
                    meta_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (project_id, comp_id)
                )
                """
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def put(self, *, project_id: str, comp_id: str, spec_hash: str, output_path: str, meta: dict[str, Any]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO motion_cache (project_id, comp_id, spec_hash, output_path, meta_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id, comp_id)
                DO UPDATE SET spec_hash=excluded.spec_hash, output_path=excluded.output_path, meta_json=excluded.meta_json, updated_at=excluded.updated_at
                """,
                (project_id, comp_id, spec_hash, output_path, json.dumps(meta), now),
            )
            conn.commit()

    def get(self, *, project_id: str, comp_id: str, spec_hash: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT spec_hash, output_path, meta_json FROM motion_cache WHERE project_id=? AND comp_id=?",
                (project_id, comp_id),
            ).fetchone()
        if row is None or row[0] != spec_hash or not Path(row[1]).is_file():
            return None
        return {"output_path": row[1], "meta": json.loads(row[2])}
