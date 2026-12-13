"""SQLite-backed persistent media asset registry with fingerprinting and provenance."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from rain.media.scanner import MediaInspection

SCHEMA_VERSION = 1


class AssetRecord(BaseModel):
    """Persisted media asset entry."""

    asset_id: str
    file_path: str
    file_name: str
    media_type: str
    file_size_bytes: int
    fast_fingerprint: str
    content_sha256: str | None = None
    proxy_path: str | None = None
    thumbnail_path: str | None = None
    provenance: Literal["imported", "generated"] = "imported"
    metadata_json: str = "{}"
    missing: bool = False
    created_at: str
    updated_at: str


class GeneratedAssetRecord(BaseModel):
    """Provenance record for a generated proxy, thumbnail, waveform, or render."""

    generated_id: str
    source_asset_id: str | None = None
    kind: Literal["proxy", "thumbnail", "contact_sheet", "waveform", "render"]
    output_path: str
    profile: str = ""
    created_at: str


def compute_fast_fingerprint(file_path: Path) -> str:
    """Compute a fast, size+head+tail SHA-256 fingerprint without reading multi-GB files fully."""
    stat = file_path.stat()
    size = stat.st_size
    hasher = hashlib.sha256()
    hasher.update(str(size).encode("utf-8"))
    chunk_size = 65536
    with file_path.open("rb") as handle:
        head = handle.read(chunk_size)
        hasher.update(head)
        if size > chunk_size:
            handle.seek(max(0, size - chunk_size))
            hasher.update(handle.read(chunk_size))
    return hasher.hexdigest()


def compute_full_sha256(file_path: Path) -> str:
    """Compute full SHA-256 digest of a file."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


class AssetRegistry:
    """SQLite persistent media asset registry."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path.resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                );
                """
            )
            row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
            current_version = int(row["v"]) if row and row["v"] is not None else 0
            if current_version < 1:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS assets (
                        asset_id TEXT PRIMARY KEY,
                        file_path TEXT NOT NULL UNIQUE,
                        file_name TEXT NOT NULL,
                        media_type TEXT NOT NULL,
                        file_size_bytes INTEGER NOT NULL,
                        fast_fingerprint TEXT NOT NULL,
                        content_sha256 TEXT,
                        proxy_path TEXT,
                        thumbnail_path TEXT,
                        provenance TEXT NOT NULL DEFAULT 'imported',
                        metadata_json TEXT NOT NULL,
                        missing INTEGER NOT NULL DEFAULT 0,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_assets_fingerprint ON assets(fast_fingerprint);

                    CREATE TABLE IF NOT EXISTS project_assets (
                        project_id TEXT NOT NULL,
                        asset_id TEXT NOT NULL,
                        added_at TEXT NOT NULL,
                        PRIMARY KEY (project_id, asset_id),
                        FOREIGN KEY (asset_id) REFERENCES assets(asset_id) ON DELETE CASCADE
                    );

                    CREATE TABLE IF NOT EXISTS generated_assets (
                        generated_id TEXT PRIMARY KEY,
                        source_asset_id TEXT,
                        kind TEXT NOT NULL,
                        output_path TEXT NOT NULL,
                        profile TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (source_asset_id) REFERENCES assets(asset_id) ON DELETE SET NULL
                    );
                    """
                )
                now = datetime.now(timezone.utc).isoformat()
                conn.execute(
                    "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                    (SCHEMA_VERSION, now),
                )

    def get_schema_version(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
            return int(row["v"]) if row and row["v"] is not None else 0

    def register_media(
        self,
        inspection: MediaInspection,
        *,
        compute_full_hash: bool = False,
        provenance: Literal["imported", "generated"] = "imported",
    ) -> AssetRecord:
        """Register or update a valid media asset in SQLite."""
        if inspection.status != "valid":
            raise ValueError(f"Cannot register non-valid media '{inspection.file_path}' (status={inspection.status})")

        file_path = Path(inspection.file_path).resolve()
        fast_fp = compute_fast_fingerprint(file_path)
        full_hash = compute_full_sha256(file_path) if compute_full_hash else None
        now = datetime.now(timezone.utc).isoformat()
        meta_json = json.dumps(inspection.model_dump(mode="json"), ensure_ascii=False)

        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM assets WHERE file_path = ?",
                (str(file_path),),
            ).fetchone()
            if existing:
                asset_id = existing["asset_id"]
                keep_hash = full_hash or existing["content_sha256"]
                conn.execute(
                    """
                    UPDATE assets
                    SET file_name = ?, media_type = ?, file_size_bytes = ?,
                        fast_fingerprint = ?, content_sha256 = ?, metadata_json = ?,
                        missing = 0, updated_at = ?
                    WHERE asset_id = ?
                    """,
                    (
                        inspection.file_name,
                        inspection.media_type,
                        inspection.file_size_bytes,
                        fast_fp,
                        keep_hash,
                        meta_json,
                        now,
                        asset_id,
                    ),
                )
            else:
                asset_id = str(uuid.uuid4())
                conn.execute(
                    """
                    INSERT INTO assets (
                        asset_id, file_path, file_name, media_type, file_size_bytes,
                        fast_fingerprint, content_sha256, provenance, metadata_json,
                        missing, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        asset_id,
                        str(file_path),
                        inspection.file_name,
                        inspection.media_type,
                        inspection.file_size_bytes,
                        fast_fp,
                        full_hash,
                        provenance,
                        meta_json,
                        now,
                        now,
                    ),
                )
            row = conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
        return self._row_to_asset(row)

    def get_asset(self, asset_id: str) -> AssetRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
        return self._row_to_asset(row) if row else None

    def list_assets(self) -> list[AssetRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM assets ORDER BY created_at ASC").fetchall()
        return [self._row_to_asset(r) for r in rows]

    def find_duplicates(self) -> dict[str, list[AssetRecord]]:
        """Group assets that share the same fast_fingerprint (potential duplicates)."""
        with self._connect() as conn:
            dup_fps = conn.execute(
                "SELECT fast_fingerprint FROM assets GROUP BY fast_fingerprint HAVING COUNT(*) > 1"
            ).fetchall()
            groups: dict[str, list[AssetRecord]] = {}
            for row in dup_fps:
                fp = row["fast_fingerprint"]
                items = conn.execute(
                    "SELECT * FROM assets WHERE fast_fingerprint = ?", (fp,)
                ).fetchall()
                groups[fp] = [self._row_to_asset(i) for i in items]
        return groups

    def check_missing_assets(self) -> list[AssetRecord]:
        """Verify each registered asset exists on disk and update missing flags."""
        missing: list[AssetRecord] = []
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM assets").fetchall()
            for r in rows:
                exists = Path(r["file_path"]).is_file()
                flag = 0 if exists else 1
                if flag != r["missing"]:
                    conn.execute(
                        "UPDATE assets SET missing = ?, updated_at = ? WHERE asset_id = ?",
                        (flag, datetime.now(timezone.utc).isoformat(), r["asset_id"]),
                    )
                if not exists:
                    rec = self._row_to_asset(r)
                    rec.missing = True
                    missing.append(rec)
        return missing

    def relink_asset(self, asset_id: str, new_path: Path) -> AssetRecord:
        """Relink an asset to a new verified local path."""
        resolved = new_path.resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"Relink target does not exist: '{resolved}'")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conflict = conn.execute(
                "SELECT asset_id FROM assets WHERE file_path = ? AND asset_id != ?",
                (str(resolved), asset_id),
            ).fetchone()
            if conflict:
                raise ValueError(
                    f"Target path '{resolved}' is already registered to asset '{conflict['asset_id']}'."
                )
            conn.execute(
                "UPDATE assets SET file_path = ?, file_name = ?, missing = 0, updated_at = ? WHERE asset_id = ?",
                (str(resolved), resolved.name, now, asset_id),
            )
            row = conn.execute("SELECT * FROM assets WHERE asset_id = ?", (asset_id,)).fetchone()
        if not row:
            raise KeyError(f"Asset '{asset_id}' not found.")
        return self._row_to_asset(row)

    def link_to_project(self, project_id: str, asset_id: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO project_assets (project_id, asset_id, added_at) VALUES (?, ?, ?)",
                (project_id, asset_id, now),
            )

    def set_proxy_path(self, asset_id: str, proxy_path: Path) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE assets SET proxy_path = ?, updated_at = ? WHERE asset_id = ?",
                (str(proxy_path.resolve()), now, asset_id),
            )

    def set_thumbnail_path(self, asset_id: str, thumbnail_path: Path) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                "UPDATE assets SET thumbnail_path = ?, updated_at = ? WHERE asset_id = ?",
                (str(thumbnail_path.resolve()), now, asset_id),
            )

    def record_generated_asset(
        self,
        kind: Literal["proxy", "thumbnail", "contact_sheet", "waveform", "render"],
        output_path: Path,
        *,
        source_asset_id: str | None = None,
        profile: str = "",
    ) -> GeneratedAssetRecord:
        gen_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        resolved = str(output_path.resolve())
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO generated_assets (generated_id, source_asset_id, kind, output_path, profile, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (gen_id, source_asset_id, kind, resolved, profile, now),
            )
        return GeneratedAssetRecord(
            generated_id=gen_id,
            source_asset_id=source_asset_id,
            kind=kind,
            output_path=resolved,
            profile=profile,
            created_at=now,
        )

    @staticmethod
    def _row_to_asset(row: sqlite3.Row) -> AssetRecord:
        return AssetRecord(
            asset_id=row["asset_id"],
            file_path=row["file_path"],
            file_name=row["file_name"],
            media_type=row["media_type"],
            file_size_bytes=row["file_size_bytes"],
            fast_fingerprint=row["fast_fingerprint"],
            content_sha256=row["content_sha256"],
            proxy_path=row["proxy_path"],
            thumbnail_path=row["thumbnail_path"],
            provenance=row["provenance"],
            metadata_json=row["metadata_json"],
            missing=bool(row["missing"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )
