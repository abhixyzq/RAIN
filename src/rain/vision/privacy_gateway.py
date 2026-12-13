"""Multimodal Privacy Gateway: scoped authorization and transfer previews for external media."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from rain.core.config import RainSettings

MediaTransferKind = Literal["frames", "contact_sheet", "audio_chunk", "proxy_video"]


class MediaTransferScope(BaseModel):
    """Explicit, narrowly scoped authorization for an external media transfer."""

    project_id: str
    asset_id: str
    provider_id: str
    operation: str
    media_type: MediaTransferKind
    max_transfer_bytes: int = Field(default=5 * 1024 * 1024, gt=0)
    expires_at_epoch: float
    user_confirmed: bool = False


class TransferPreview(BaseModel):
    """Human-readable preview of what would be transmitted externally."""

    destination_provider: str
    operation: str
    media_type: MediaTransferKind
    item_count: int
    duration_seconds: float = 0.0
    estimated_bytes: int
    data_use_conditions: str
    private_paths_stripped: bool = True


class MultimodalPrivacyGateway:
    """Enforces default-deny and strictly scoped external media transfer rules."""

    def __init__(self, settings: RainSettings) -> None:
        self.settings = settings
        self._grants: list[MediaTransferScope] = []

    def grant(self, scope: MediaTransferScope) -> None:
        if not scope.user_confirmed:
            raise PermissionError("Media transfer grant requires explicit user_confirmed=True.")
        self._grants.append(scope)

    def build_preview(
        self,
        *,
        provider_id: str,
        operation: str,
        media_type: MediaTransferKind,
        file_paths: list[Path],
        duration_seconds: float = 0.0,
    ) -> TransferPreview:
        total_bytes = sum(p.stat().st_size for p in file_paths if p.is_file())
        conditions = (
            "Google AI Studio Free Tier: prompts/media may be reviewed by Google outside EEA/UK."
            if provider_id == "gemini"
            else f"Provider '{provider_id}' free-tier API terms apply; no deletion guarantee beyond API response lifecycle."
        )
        return TransferPreview(
            destination_provider=provider_id,
            operation=operation,
            media_type=media_type,
            item_count=len(file_paths),
            duration_seconds=round(duration_seconds, 2),
            estimated_bytes=total_bytes,
            data_use_conditions=conditions,
            private_paths_stripped=True,
        )

    def authorize_transfer(
        self,
        *,
        project_id: str,
        asset_id: str,
        provider_id: str,
        operation: str,
        media_type: MediaTransferKind,
        estimated_bytes: int,
    ) -> None:
        if not self.settings.allow_external_media_upload:
            raise PermissionError(
                "External media upload is disabled (RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false)."
            )
        now = time.time()
        for g in self._grants:
            if (
                g.user_confirmed
                and g.project_id == project_id
                and g.asset_id == asset_id
                and g.provider_id == provider_id
                and g.operation == operation
                and g.media_type == media_type
                and g.expires_at_epoch >= now
            ):
                if estimated_bytes > g.max_transfer_bytes:
                    raise PermissionError(
                        f"Transfer size ({estimated_bytes} B) exceeds authorized max ({g.max_transfer_bytes} B)."
                    )
                return
        raise PermissionError(
            f"No active scoped transfer authorization for project={project_id}, asset={asset_id}, "
            f"provider={provider_id}, media_type={media_type}."
        )
