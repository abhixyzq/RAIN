"""Persistent SQLite Workflow Checkpoint & Manifest Manager (Restart & Resume Recovery)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from rain.core.security import validate_local_path
from rain.orchestration.schemas import ProductionManifest, WorkflowCheckpoint


class CheckpointManager:
    """Persists workflow checkpoints and production manifests per project_id & workflow_id."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = validate_local_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS workflow_checkpoints (
                    workflow_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    checkpoint_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS workflow_manifests (
                    workflow_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    manifest_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def save_checkpoint(self, cp: WorkflowCheckpoint) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO workflow_checkpoints (workflow_id, project_id, checkpoint_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(workflow_id)
                DO UPDATE SET checkpoint_json=excluded.checkpoint_json, updated_at=excluded.updated_at
                """,
                (cp.workflow_id, cp.project_id, cp.model_dump_json(), now),
            )
            conn.commit()

    def load_checkpoint(self, workflow_id: str) -> WorkflowCheckpoint | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT checkpoint_json FROM workflow_checkpoints WHERE workflow_id=?",
                (workflow_id,),
            ).fetchone()
        return WorkflowCheckpoint.model_validate_json(row[0]) if row else None

    def save_manifest(self, manifest: ProductionManifest) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO workflow_manifests (workflow_id, project_id, manifest_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(workflow_id)
                DO UPDATE SET manifest_json=excluded.manifest_json, updated_at=excluded.updated_at
                """,
                (manifest.workflow_id, manifest.project_id, manifest.model_dump_json(), now),
            )
            conn.commit()

    def load_manifest(self, workflow_id: str) -> ProductionManifest | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT manifest_json FROM workflow_manifests WHERE workflow_id=?",
                (workflow_id,),
            ).fetchone()
        return ProductionManifest.model_validate_json(row[0]) if row else None
