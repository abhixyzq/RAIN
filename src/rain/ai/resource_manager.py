"""Hardware-aware AI resource manager: dynamic RAM, concurrency, and lazy load/unload."""

from __future__ import annotations

import threading
from collections import OrderedDict
from pathlib import Path

from pydantic import BaseModel

from rain.system.capabilities import classify_execution_profile
from rain.system.hardware import HardwareSnapshot, detect_hardware


class ResourceBudget(BaseModel):
    """Measured host resource budget for AI inference."""

    profile: str
    total_ram_gb: float
    available_ram_gb: float
    safe_model_ram_budget_gb: float
    free_disk_gb: float
    cpu_thread_budget: int
    recommended_max_context: int
    max_concurrent_models: int


class AIResourceManager:
    """Manages lazy model loading, LRU unloading, memory budgets, and concurrency."""

    def __init__(self, workspace_root: Path | None = None, *, os_headroom_gb: float = 0.75) -> None:
        self.workspace_root = workspace_root
        self.os_headroom_gb = os_headroom_gb
        self._loaded_models: OrderedDict[str, float] = OrderedDict()
        self._concurrency_lock = threading.Semaphore(1)

    def measure_budget(self, hardware: HardwareSnapshot | None = None) -> ResourceBudget:
        hw = hardware or detect_hardware(self.workspace_root)
        profile = classify_execution_profile(hw)
        avail_ram = hw.memory.available_gb
        safe_ram = round(max(0.0, avail_ram - self.os_headroom_gb), 2)
        cpu_threads = max(1, min(hw.cpu.logical_cores - 2, 8)) if hw.cpu.logical_cores > 4 else max(1, hw.cpu.logical_cores)
        max_ctx = 8192 if safe_ram >= 4.0 else 4096
        max_conc = 1 if profile.value in {"cpu_only", "integrated_gpu"} else 2

        return ResourceBudget(
            profile=profile.value,
            total_ram_gb=hw.memory.total_gb,
            available_ram_gb=avail_ram,
            safe_model_ram_budget_gb=safe_ram,
            free_disk_gb=hw.disk.free_gb,
            cpu_thread_budget=cpu_threads,
            recommended_max_context=max_ctx,
            max_concurrent_models=max_conc,
        )

    def can_fit_model(self, estimated_ram_gb: float, budget: ResourceBudget | None = None) -> tuple[bool, str]:
        b = budget or self.measure_budget()
        if estimated_ram_gb <= b.safe_model_ram_budget_gb:
            return True, f"Model ({estimated_ram_gb} GB) fits within safe available RAM ({b.safe_model_ram_budget_gb} GB)."
        return (
            False,
            f"Model requires ~{estimated_ram_gb} GB RAM, but only {b.safe_model_ram_budget_gb} GB safe RAM is available "
            f"(total={b.total_ram_gb} GB, free={b.available_ram_gb} GB).",
        )

    def acquire_slot(self, timeout: float = 10.0) -> bool:
        return self._concurrency_lock.acquire(timeout=timeout)

    def release_slot(self) -> None:
        self._concurrency_lock.release()

    def mark_loaded(self, model_id: str, estimated_ram_gb: float, *, max_resident: int = 1) -> list[str]:
        """Track loaded models with LRU eviction to prevent OOM from multiple large models."""
        evicted: list[str] = []
        if model_id in self._loaded_models:
            self._loaded_models.move_to_end(model_id)
            return evicted
        while len(self._loaded_models) >= max_resident:
            old_id, _ = self._loaded_models.popitem(last=False)
            evicted.append(old_id)
        self._loaded_models[model_id] = estimated_ram_gb
        return evicted

    def loaded_models(self) -> list[str]:
        return list(self._loaded_models.keys())
