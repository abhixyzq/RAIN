"""AI Cost and Usage Tracking Registry with FREE_ONLY enforcement."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field

from rain.ai.providers.base import CostClassification


class UsageRecord(BaseModel):
    """Single AI inference usage & cost audit record."""

    record_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    provider_id: str
    model_id: str
    is_local: bool
    cost_classification: CostClassification
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    duration_ms: float = 0.0
    free_tier_conditions: str = "Local execution (zero software/API fee; electricity/hardware excluded)"
    known_monetary_charge_usd: float | None = 0.0
    unknown_billing: bool = False


def assert_cost_policy(cost_classification: CostClassification, *, free_only: bool = True) -> None:
    """Block paid or unverified cloud providers when FREE_ONLY mode is active."""
    if not free_only:
        return
    if cost_classification == CostClassification.PAID:
        raise PermissionError("Provider blocked: PAID providers are prohibited under FREE_ONLY policy.")
    if cost_classification == CostClassification.UNVERIFIED_CLOUD:
        raise PermissionError(
            "Provider blocked: UNVERIFIED_CLOUD billing status cannot be treated as zero-cost under FREE_ONLY."
        )


class CostUsageTracker:
    """SQLite-backed AI usage and cost-policy tracker."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path.resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ai_usage (
                    record_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    provider_id TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    record_json TEXT NOT NULL
                )
                """
            )

    def record_usage(self, entry: UsageRecord) -> UsageRecord:
        if entry.cost_classification == CostClassification.UNVERIFIED_CLOUD:
            entry.unknown_billing = True
            entry.known_monetary_charge_usd = None
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO ai_usage (record_id, timestamp, provider_id, model_id, record_json) VALUES (?, ?, ?, ?, ?)",
                (entry.record_id, entry.timestamp, entry.provider_id, entry.model_id, entry.model_dump_json()),
            )
        return entry

    def list_usage(self) -> list[UsageRecord]:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT record_json FROM ai_usage ORDER BY timestamp ASC").fetchall()
        return [UsageRecord.model_validate_json(r["record_json"]) for r in rows]

    def summary(self) -> dict[str, object]:
        records = self.list_usage()
        return {
            "total_requests": len(records),
            "local_requests": sum(1 for r in records if r.is_local),
            "remote_requests": sum(1 for r in records if not r.is_local),
            "total_tokens": sum(r.total_tokens or 0 for r in records),
            "unverified_billing_requests": sum(1 for r in records if r.unknown_billing),
            "known_software_api_charges_usd": round(
                sum(r.known_monetary_charge_usd or 0.0 for r in records), 4
            ),
            "note": "Zero software/API cost does not include local electricity, hardware, or storage costs.",
        }
