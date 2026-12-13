"""Optional Hugging Face Hub integration with strict safety and approval gates."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from huggingface_hub import HfApi, hf_hub_download
from pydantic import BaseModel, Field

from rain.ai.guardian import sanitize_untrusted_text
from rain.ai.model_hub import SAFE_MODEL_EXTENSIONS
from rain.core.security import SecurityViolationError, validate_local_path


class HfRepoFile(BaseModel):
    """Safe metadata for a single file in a Hugging Face repository."""

    filename: str
    size_bytes: int = 0
    is_safe_format: bool = False


class HfRepoMetadata(BaseModel):
    """Sanitized metadata for a Hugging Face repository."""

    repo_id: str
    revision: str
    license: str = "unknown"
    tags: list[str] = Field(default_factory=list)
    files: list[HfRepoFile] = Field(default_factory=list)
    total_safe_bytes: int = 0


class DownloadPlan(BaseModel):
    """Resource-checked download plan requiring explicit user approval."""

    repo_id: str
    filename: str
    revision: str
    estimated_size_bytes: int
    estimated_size_gb: float
    free_disk_gb: float
    fits_disk: bool
    approval_required: bool = True
    target_dir: str
    warnings: list[str] = Field(default_factory=list)


class HuggingFaceClient:
    """Anonymous-first, safe Hugging Face repository inspector and downloader."""

    def __init__(self, *, allow_network: bool = False) -> None:
        self.allow_network = allow_network
        self._api = HfApi()

    def get_repo_metadata(self, repo_id: str, *, revision: str = "main") -> HfRepoMetadata:
        """Fetch repository metadata anonymously without executing remote code."""
        if not self.allow_network:
            raise PermissionError("Network access is disabled. Enable explicit authorization to query Hugging Face.")

        info = self._api.model_info(repo_id=repo_id, revision=revision, files_metadata=True, token=False)
        tags = [sanitize_untrusted_text(str(t)) for t in (info.tags or [])]
        license_name = "unknown"
        for tag in tags:
            if tag.startswith("license:"):
                license_name = tag.split(":", 1)[1]
                break

        files: list[HfRepoFile] = []
        total_safe = 0
        for sibling in info.siblings or []:
            fname = sanitize_untrusted_text(str(sibling.rfilename))
            size = int(getattr(sibling, "size", 0) or 0)
            is_safe = Path(fname).suffix.lower() in SAFE_MODEL_EXTENSIONS
            if is_safe:
                total_safe += size
            files.append(HfRepoFile(filename=fname, size_bytes=size, is_safe_format=is_safe))

        return HfRepoMetadata(
            repo_id=repo_id,
            revision=str(getattr(info, "sha", revision) or revision),
            license=license_name,
            tags=tags[:30],
            files=files,
            total_safe_bytes=total_safe,
        )

    def plan_download(
        self,
        repo_id: str,
        filename: str,
        models_dir: Path,
        *,
        revision: str = "main",
        estimated_size_bytes: int = 0,
    ) -> DownloadPlan:
        """Create a validated download plan with disk-space and format checks."""
        safe_dir = validate_local_path(models_dir)
        safe_dir.mkdir(parents=True, exist_ok=True)
        suffix = Path(filename).suffix.lower()
        warnings: list[str] = []

        if suffix not in SAFE_MODEL_EXTENSIONS:
            raise SecurityViolationError(
                f"Unsafe or unsupported model format '{suffix}'. Allowed: {sorted(SAFE_MODEL_EXTENSIONS)}"
            )

        if estimated_size_bytes == 0 and self.allow_network:
            meta = self.get_repo_metadata(repo_id, revision=revision)
            revision = meta.revision
            for f in meta.files:
                if f.filename == filename:
                    estimated_size_bytes = f.size_bytes
                    break

        free_gb = round(shutil.disk_usage(safe_dir).free / (1024**3), 2)
        est_gb = round(estimated_size_bytes / (1024**3), 3)
        fits_disk = free_gb > (est_gb + 2.0)  # Require 2 GB headroom
        if not fits_disk:
            warnings.append(f"Insufficient disk space: {free_gb} GB free, need ~{est_gb + 2.0:.2f} GB.")

        return DownloadPlan(
            repo_id=repo_id,
            filename=filename,
            revision=revision,
            estimated_size_bytes=estimated_size_bytes,
            estimated_size_gb=est_gb,
            free_disk_gb=free_gb,
            fits_disk=fits_disk,
            approval_required=True,
            target_dir=str(safe_dir),
            warnings=warnings,
        )

    def download_model(
        self,
        plan: DownloadPlan,
        *,
        approved: bool = False,
    ) -> Path:
        """Download a planned model file only when explicitly approved and disk checks pass."""
        if not approved:
            raise PermissionError("Model download requires explicit user approval (approved=True).")
        if not self.allow_network:
            raise PermissionError("Network access is disabled.")
        if not plan.fits_disk:
            raise RuntimeError("Insufficient disk space for planned model download.")

        target_dir = validate_local_path(plan.target_dir)
        local_file = hf_hub_download(
            repo_id=plan.repo_id,
            filename=plan.filename,
            revision=plan.revision,
            local_dir=str(target_dir),
            token=False,
        )
        return Path(local_file).resolve()

    @staticmethod
    def discover_local_cache(cache_root: Path | None = None) -> list[Path]:
        """Discover locally cached GGUF/safetensors files without network calls."""
        root = (cache_root or (Path.home() / ".cache" / "huggingface" / "hub")).resolve()
        if not root.is_dir():
            return []
        return sorted(
            p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in SAFE_MODEL_EXTENSIONS
        )
