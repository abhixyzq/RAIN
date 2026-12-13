"""RAIN Model Hub: SQLite-backed AI model registry, discovery, and integrity checks."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

MODEL_HUB_SCHEMA_VERSION = 1
SAFE_MODEL_EXTENSIONS = {".gguf", ".safetensors", ".onnx"}


class ModelRecord(BaseModel):
    """Complete metadata record for a local or cataloged AI model."""

    model_id: str
    name: str
    family: str = "unknown"
    version: str = "1.0"
    provider: str = "ollama"
    repo_source: str = ""
    revision: str = ""
    architecture: str = "transformer"
    parameter_count: str = "unknown"
    file_format: Literal["gguf", "safetensors", "onnx", "ollama_blob", "unknown"] = "unknown"
    quantization: str = "unknown"
    download_size_bytes: int = 0
    installed_size_bytes: int = 0
    estimated_ram_gb: float = Field(default=2.0, ge=0.0)
    supported_hardware: list[str] = Field(default_factory=lambda: ["cpu", "integrated_gpu"])
    supported_tasks: list[str] = Field(default_factory=lambda: ["text", "structured_json"])
    context_length: int = Field(default=8192, ge=1)
    supports_structured_output: bool = False
    supports_tool_calling: bool = False
    supports_vision: bool = False
    supports_reasoning: bool = False
    modalities: list[str] = Field(default_factory=lambda: ["text"])
    languages: list[str] = Field(default_factory=lambda: ["en"])
    license: str = "unknown"
    commercial_use: Literal["allowed", "restricted", "non_commercial", "unknown"] = "unknown"
    pricing_known: bool = False
    input_price_per_token: float | None = None
    output_price_per_token: float | None = None
    cost_classification: str = "unverified_cloud"
    account_eligible: bool = False
    verification_source: str = ""
    last_verified_at: str | None = None
    rate_limit_info: str = ""
    availability_status: Literal["available", "deprecated", "unavailable"] = "available"
    privacy_characteristics: str = "local_private"
    known_limitations: list[str] = Field(default_factory=list)
    installation_status: Literal["installed", "not_installed", "missing_file", "cloud_remote"] = "not_installed"
    verification_status: Literal["verified", "unverified", "failed"] = "unverified"
    local_path: str | None = None
    sha256: str | None = None
    benchmark_history: list[dict[str, Any]] = Field(default_factory=list)
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def compute_model_sha256(file_path: Path) -> str:
    """Compute SHA-256 checksum of a local model file."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(4 * 1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


class ModelHub:
    """Persistent SQLite registry for AI models."""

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
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS models (
                        model_id TEXT PRIMARY KEY,
                        record_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                    (MODEL_HUB_SCHEMA_VERSION, datetime.now(timezone.utc).isoformat()),
                )

    def register_model(self, record: ModelRecord) -> ModelRecord:
        """Insert or update a model record."""
        record.updated_at = datetime.now(timezone.utc).isoformat()
        payload = record.model_dump_json()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO models (model_id, record_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(model_id) DO UPDATE SET
                    record_json = excluded.record_json,
                    updated_at = excluded.updated_at
                """,
                (record.model_id, payload, record.updated_at),
            )
        return record

    def get_model(self, model_id: str) -> ModelRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT record_json FROM models WHERE model_id = ?", (model_id,)).fetchone()
        return ModelRecord.model_validate_json(row["record_json"]) if row else None

    def list_models(self) -> list[ModelRecord]:
        with self._connect() as conn:
            rows = conn.execute("SELECT record_json FROM models ORDER BY model_id ASC").fetchall()
        return [ModelRecord.model_validate_json(r["record_json"]) for r in rows]

    def remove_model_reference(self, model_id: str) -> bool:
        """Remove a model reference from the registry. Never deletes weight files on disk."""
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM models WHERE model_id = ?", (model_id,))
            return cur.rowcount > 0

    def validate_model_file(self, model_id: str, *, compute_hash: bool = False) -> ModelRecord:
        """Validate a registered local model file format, existence, and optional SHA-256."""
        rec = self.get_model(model_id)
        if rec is None:
            raise KeyError(f"Model '{model_id}' not found in Model Hub.")
        if not rec.local_path:
            return rec

        path = Path(rec.local_path)
        if not path.is_file():
            rec.installation_status = "missing_file"
            rec.verification_status = "failed"
            return self.register_model(rec)

        if path.suffix.lower() not in SAFE_MODEL_EXTENSIONS:
            rec.verification_status = "failed"
            return self.register_model(rec)

        rec.installed_size_bytes = path.stat().st_size
        rec.installation_status = "installed"
        if compute_hash:
            digest = compute_model_sha256(path)
            if rec.sha256 and rec.sha256 != digest:
                rec.verification_status = "failed"
            else:
                rec.sha256 = digest
                rec.verification_status = "verified"
        return self.register_model(rec)

    def discover_local_models(self, models_dir: Path) -> list[ModelRecord]:
        """Scan a local directory for safe model weights (.gguf, .safetensors, .onnx) and register them."""
        root = models_dir.resolve()
        if not root.is_dir():
            return []
        discovered: list[ModelRecord] = []
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in SAFE_MODEL_EXTENSIONS:
                continue
            model_id = f"local/{path.stem}"
            size_bytes = path.stat().st_size
            est_ram = round(max(0.5, (size_bytes / (1024**3)) * 1.35), 2)
            fmt = path.suffix.lstrip(".").lower()
            rec = ModelRecord(
                model_id=model_id,
                name=path.name,
                provider="local_file",
                file_format=fmt if fmt in {"gguf", "safetensors", "onnx"} else "unknown",
                installed_size_bytes=size_bytes,
                estimated_ram_gb=est_ram,
                installation_status="installed",
                verification_status="unverified",
                local_path=str(path),
            )
            discovered.append(self.register_model(rec))
        return discovered

    def append_benchmark(self, model_id: str, benchmark_entry: dict[str, Any]) -> ModelRecord:
        rec = self.get_model(model_id)
        if rec is None:
            raise KeyError(f"Model '{model_id}' not found.")
        rec.benchmark_history.append(benchmark_entry)
        return self.register_model(rec)

    def upsert_cloud_model(self, discovered: Any) -> ModelRecord:
        """Register/refresh a cloud model while preserving historical benchmark records."""
        full_id = f"{discovered.provider_id}/{discovered.model_id}"
        existing = self.get_model(full_id)
        history = existing.benchmark_history if existing else []
        now = datetime.now(timezone.utc).isoformat()
        rec = ModelRecord(
            model_id=full_id,
            name=discovered.display_name,
            family=discovered.family,
            provider=discovered.provider_id,
            modalities=list(discovered.modalities),
            supported_tasks=list(discovered.modalities),
            context_length=discovered.context_length,
            supports_structured_output=discovered.supports_structured_output,
            supports_tool_calling=discovered.supports_tool_calling,
            supports_vision=("image" in discovered.modalities or "video" in discovered.modalities),
            supports_reasoning=discovered.supports_reasoning,
            languages=["en", "hi"],
            pricing_known=discovered.pricing_known,
            input_price_per_token=discovered.input_price_per_token,
            output_price_per_token=discovered.output_price_per_token,
            cost_classification=discovered.cost_classification.value,
            account_eligible=discovered.account_eligible,
            verification_source=f"{discovered.provider_id}_models_api",
            last_verified_at=now,
            rate_limit_info=discovered.free_tier_conditions,
            availability_status="available",
            privacy_characteristics=f"cloud_provider:{discovered.provider_id}",
            installation_status="cloud_remote",
            verification_status="verified" if discovered.account_eligible else "unverified",
            estimated_ram_gb=0.0,
            benchmark_history=history,
        )
        return self.register_model(rec)

    def mark_deprecated_for_provider(self, provider_id: str, active_full_ids: set[str]) -> int:
        """Mark previously discovered cloud models absent from latest API listing as deprecated."""
        count = 0
        for rec in self.list_models():
            if rec.provider == provider_id and rec.model_id not in active_full_ids and rec.availability_status != "deprecated":
                rec.availability_status = "deprecated"
                self.register_model(rec)
                count += 1
        return count
