"""RAIN Memory Foundation: project-isolated SQLite structured memory with privacy guards."""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from rain.core.security import SecurityViolationError

MemoryCategory = Literal[
    "project_knowledge",
    "creative_preference",
    "editing_decision",
    "workflow_record",
    "model_performance",
    "user_feedback",
    "skill_execution",
]

_SECRET_PATTERN = re.compile(
    r"(?i)(api[_-]?key|secret|password|bearer|token)\s*[:=]\s*['\"]?[A-Za-z0-9._\-]{6,}"
)


class MemoryEntry(BaseModel):
    """Single project-isolated memory record (not model retraining)."""

    memory_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str
    category: MemoryCategory
    title: str
    content: str
    tags: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ProjectMemoryStore:
    """SQLite-backed project-isolated memory store."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path.resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS project_memory (
                    memory_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    entry_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_memory_project ON project_memory(project_id)"
            )

    @staticmethod
    def _assert_no_secrets(text: str) -> None:
        if _SECRET_PATTERN.search(text):
            raise SecurityViolationError(
                "Refusing to store potential secret, token, or credential in project memory."
            )

    def add(self, entry: MemoryEntry) -> MemoryEntry:
        self._assert_no_secrets(entry.title)
        self._assert_no_secrets(entry.content)
        entry.updated_at = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO project_memory (memory_id, project_id, category, entry_json, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (entry.memory_id, entry.project_id, entry.category, entry.model_dump_json(), entry.updated_at),
            )
        return entry

    def list_for_project(
        self,
        project_id: str,
        *,
        category: MemoryCategory | None = None,
    ) -> list[MemoryEntry]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            if category:
                rows = conn.execute(
                    "SELECT entry_json FROM project_memory WHERE project_id = ? AND category = ? ORDER BY updated_at ASC",
                    (project_id, category),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT entry_json FROM project_memory WHERE project_id = ? ORDER BY updated_at ASC",
                    (project_id,),
                ).fetchall()
        return [MemoryEntry.model_validate_json(r["entry_json"]) for r in rows]

    def search(self, project_id: str, query: str, *, limit: int = 5) -> list[MemoryEntry]:
        """Lightweight local keyword/token overlap retrieval strictly isolated to `project_id`."""
        q_tokens = {tok for tok in re.findall(r"\w+", query.lower()) if len(tok) > 1}
        entries = self.list_for_project(project_id)
        if not q_tokens:
            return entries[:limit]
        scored: list[tuple[int, MemoryEntry]] = []
        for e in entries:
            haystack = set(re.findall(r"\w+", f"{e.title} {e.content} {' '.join(e.tags)}".lower()))
            score = len(q_tokens & haystack)
            if score > 0:
                scored.append((score, e))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [e for _, e in scored[:limit]]

    def update(self, memory_id: str, project_id: str, *, content: str) -> MemoryEntry:
        self._assert_no_secrets(content)
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT entry_json FROM project_memory WHERE memory_id = ? AND project_id = ?",
                (memory_id, project_id),
            ).fetchone()
            if not row:
                raise KeyError(f"Memory '{memory_id}' not found for project '{project_id}'.")
            entry = MemoryEntry.model_validate_json(row["entry_json"])
            entry.content = content
            entry.updated_at = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "UPDATE project_memory SET entry_json = ?, updated_at = ? WHERE memory_id = ? AND project_id = ?",
                (entry.model_dump_json(), entry.updated_at, memory_id, project_id),
            )
        return entry

    def delete(self, memory_id: str, project_id: str) -> bool:
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.execute(
                "DELETE FROM project_memory WHERE memory_id = ? AND project_id = ?",
                (memory_id, project_id),
            )
            return cur.rowcount > 0

    def delete_project_memory(self, project_id: str) -> int:
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.execute("DELETE FROM project_memory WHERE project_id = ?", (project_id,))
            return cur.rowcount

    def export_project_memory(self, project_id: str) -> str:
        entries = self.list_for_project(project_id)
        return json.dumps([e.model_dump(mode="json") for e in entries], indent=2, ensure_ascii=False)
