"""RAIN Cache: Project-isolated, fingerprint-verified inference and metadata cache."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path

from pydantic import BaseModel

from rain.ai.providers.base import InferenceRequest, InferenceResponse


class CacheStats(BaseModel):
    """Summary of project-isolated inference cache entries."""

    total_entries: int
    valid_entries: int
    expired_entries: int


def compute_request_fingerprint(
    request: InferenceRequest,
    *,
    provider_id: str,
    project_id: str,
    policy_signature: str = "FREE_ONLY",
) -> str:
    """Compute a deterministic SHA-256 fingerprint without including credentials."""
    payload = {
        "project_id": project_id,
        "provider_id": provider_id,
        "model_id": request.model_id,
        "system": request.system_instruction or "",
        "prompt": request.prompt or "",
        "messages": [m.model_dump(mode="json") for m in request.messages],
        "json_schema": request.json_schema,
        "temperature": request.temperature,
        "policy": policy_signature,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class InferenceCache:
    """SQLite-backed project-isolated inference cache (never caches failures or secrets)."""

    def __init__(self, db_path: Path, *, default_ttl_seconds: float = 3600.0) -> None:
        self.db_path = db_path.resolve()
        self.default_ttl_seconds = default_ttl_seconds
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS inference_cache (
                    cache_key TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    provider_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    expires_at REAL NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_cache_project ON inference_cache(project_id)")

    def get(self, cache_key: str, *, project_id: str) -> InferenceResponse | None:
        now = time.time()
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT response_json, expires_at FROM inference_cache WHERE cache_key = ? AND project_id = ?",
                (cache_key, project_id),
            ).fetchone()
        if not row or float(row["expires_at"]) < now:
            return None
        return InferenceResponse.model_validate_json(row["response_json"])

    def put(
        self,
        cache_key: str,
        *,
        project_id: str,
        response: InferenceResponse,
        ttl_seconds: float | None = None,
    ) -> None:
        if not response.content.strip():
            return  # Never cache empty/failed outputs
        expires_at = time.time() + (ttl_seconds if ttl_seconds is not None else self.default_ttl_seconds)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO inference_cache (cache_key, project_id, provider_id, model_id, response_json, expires_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    response_json = excluded.response_json,
                    expires_at = excluded.expires_at
                """,
                (cache_key, project_id, response.provider_id, response.model_id, response.model_dump_json(), expires_at),
            )

    def invalidate_project(self, project_id: str) -> int:
        with sqlite3.connect(self.db_path) as conn:
            cur = conn.execute("DELETE FROM inference_cache WHERE project_id = ?", (project_id,))
            return cur.rowcount

    def stats(self) -> CacheStats:
        now = time.time()
        with sqlite3.connect(self.db_path) as conn:
            total = conn.execute("SELECT COUNT(*) FROM inference_cache").fetchone()[0]
            valid = conn.execute("SELECT COUNT(*) FROM inference_cache WHERE expires_at >= ?", (now,)).fetchone()[0]
        return CacheStats(total_entries=total, valid_entries=valid, expired_entries=total - valid)
