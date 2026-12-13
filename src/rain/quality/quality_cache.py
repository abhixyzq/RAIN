"""Project-Isolated SQLite Quality History & User Feedback Store."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from rain.core.security import validate_local_path
from rain.quality.schemas import FinalQualityReport, UserFeedback


class QualityHistoryStore:
    """Persists quality inspection reports and scoped user feedback per project."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = validate_local_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS quality_reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS user_feedback (
                    feedback_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    feedback_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(str(self.db_path))

    def save_report(self, report: FinalQualityReport) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO quality_reports (project_id, report_json, created_at) VALUES (?, ?, ?)",
                (report.project_id, report.model_dump_json(), now),
            )
            conn.commit()

    def list_reports(self, project_id: str) -> list[FinalQualityReport]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT report_json FROM quality_reports WHERE project_id=? ORDER BY id DESC",
                (project_id,),
            ).fetchall()
        return [FinalQualityReport.model_validate_json(r[0]) for r in rows]

    def save_feedback(self, fb: UserFeedback) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO user_feedback (feedback_id, project_id, feedback_json, created_at) VALUES (?, ?, ?, ?)",
                (fb.feedback_id, fb.project_id, fb.model_dump_json(), fb.created_at_utc),
            )
            conn.commit()

    def list_feedback(self, project_id: str) -> list[UserFeedback]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT feedback_json FROM user_feedback WHERE project_id=?",
                (project_id,),
            ).fetchall()
        return [UserFeedback.model_validate_json(r[0]) for r in rows]
