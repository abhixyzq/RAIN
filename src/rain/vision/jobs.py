"""Resource-aware Analysis Job Engine with cancellation, caching, and project isolation."""

from __future__ import annotations

import shutil
import threading
import uuid
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, Field

from rain.ai.resource_manager import AIResourceManager


class AnalysisJobStatus(str, Enum):
    """Lifecycle states for footage analysis jobs."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    PARTIAL = "partial"
    AWAITING_AUTHORIZATION = "awaiting_authorization"
    QUOTA_BLOCKED = "quota_blocked"


class AnalysisJobRecord(BaseModel):
    """Tracked footage analysis job."""

    job_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    project_id: str
    asset_ids: list[str] = Field(default_factory=list)
    status: AnalysisJobStatus = AnalysisJobStatus.PENDING
    progress_percent: float = 0.0
    completed_assets: list[str] = Field(default_factory=list)
    failed_assets: dict[str, str] = Field(default_factory=dict)
    error_message: str = ""
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class AnalysisJobEngine:
    """Executes bounded, cancellable, resource-checked analysis jobs per project."""

    def __init__(self, workspace_root: Path | None = None) -> None:
        self.workspace_root = workspace_root or Path.cwd()
        self.resource_manager = AIResourceManager(self.workspace_root)
        self._jobs: dict[str, AnalysisJobRecord] = {}

    def list_jobs(self, project_id: str | None = None) -> list[AnalysisJobRecord]:
        jobs = list(self._jobs.values())
        if project_id:
            jobs = [j for j in jobs if j.project_id == project_id]
        return jobs

    def run_batch(
        self,
        *,
        project_id: str,
        asset_items: list[tuple[str, Path]],
        worker_fn: Callable[[str, Path], None],
        cancel_event: threading.Event | None = None,
        min_free_disk_gb: float = 0.5,
        min_free_ram_gb: float = 0.5,
    ) -> AnalysisJobRecord:
        job = AnalysisJobRecord(
            project_id=project_id,
            asset_ids=[aid for aid, _ in asset_items],
            status=AnalysisJobStatus.RUNNING,
        )
        self._jobs[job.job_id] = job

        budget = self.resource_manager.measure_budget()
        free_disk = round(shutil.disk_usage(self.workspace_root).free / (1024**3), 2)
        if free_disk < min_free_disk_gb or budget.available_ram_gb < min_free_ram_gb:
            job.status = AnalysisJobStatus.FAILED
            job.error_message = (
                f"Insufficient resources for analysis job (free_disk={free_disk}GB, free_ram={budget.available_ram_gb}GB)."
            )
            job.updated_at = datetime.now(timezone.utc).isoformat()
            return job

        total = max(1, len(asset_items))
        for idx, (aid, path) in enumerate(asset_items, start=1):
            if cancel_event is not None and cancel_event.is_set():
                job.status = AnalysisJobStatus.CANCELLED
                job.error_message = "Job cancelled by user."
                job.updated_at = datetime.now(timezone.utc).isoformat()
                return job
            try:
                worker_fn(aid, path)
                job.completed_assets.append(aid)
            except Exception as exc:
                job.failed_assets[aid] = str(exc)
            job.progress_percent = round((idx / total) * 100.0, 1)
            job.updated_at = datetime.now(timezone.utc).isoformat()

        if job.failed_assets and job.completed_assets:
            job.status = AnalysisJobStatus.PARTIAL
        elif job.failed_assets and not job.completed_assets:
            job.status = AnalysisJobStatus.FAILED
        else:
            job.status = AnalysisJobStatus.COMPLETED
        job.updated_at = datetime.now(timezone.utc).isoformat()
        return job
