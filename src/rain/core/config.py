"""Validated application configuration and path safety utilities."""

from __future__ import annotations

import os
from enum import Enum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class ExecutionProfile(str, Enum):
    """Supported hardware-based execution profiles."""

    AUTO = "auto"
    CPU_ONLY = "cpu_only"
    INTEGRATED_GPU = "integrated_gpu"
    DEDICATED_GPU = "dedicated_gpu"
    WORKSTATION = "workstation"


class LogFormat(str, Enum):
    """Supported log output formats."""

    JSON = "json"
    TEXT = "text"


def resolve_safe_path(base_dir: Path, target: str | Path) -> Path:
    """Resolve `target` inside `base_dir` and reject path traversal escapes."""
    resolved_base = base_dir.resolve()
    candidate = Path(target)
    if not candidate.is_absolute():
        candidate = resolved_base / candidate
    resolved_target = candidate.resolve()
    try:
        resolved_target.relative_to(resolved_base)
    except ValueError as exc:
        raise ValueError(
            f"Path '{target}' resolves outside approved base directory '{resolved_base}'."
        ) from exc
    return resolved_target


class RainSettings(BaseModel):
    """Validated runtime settings for RAIN."""

    env: Literal["development", "production", "test"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: LogFormat = LogFormat.JSON
    log_dir: Path = Path("logs")

    workspace_root: Path = Field(default_factory=Path.cwd)
    projects_dir: Path = Path("projects")
    cache_dir: Path = Path("cache")
    models_dir: Path = Path("models")

    execution_profile: ExecutionProfile = ExecutionProfile.AUTO
    allow_external_services: bool = False
    allow_auto_model_download: bool = False
    max_proxy_width: int = Field(default=1280, ge=320, le=3840)

    # Phase 03.2 AI Policy & Cloud Settings
    ai_mode: Literal["FREE_ONLY", "LOCAL_ONLY", "HYBRID_FREE"] = "FREE_ONLY"
    allow_paid_api: bool = False
    allow_paid_fallback: bool = False
    allow_cloud_inference: bool = False
    allow_local_inference: bool = True
    allow_external_media_upload: bool = False

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: str) -> str:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("workspace_root", mode="after")
    @classmethod
    def _resolve_workspace_root(cls, value: Path) -> Path:
        return value.resolve()

    @model_validator(mode="after")
    def _resolve_and_validate_subdirectories(self) -> "RainSettings":
        for attr in ("log_dir", "projects_dir", "cache_dir", "models_dir"):
            raw_path: Path = getattr(self, attr)
            setattr(self, attr, resolve_safe_path(self.workspace_root, raw_path))
        return self


def _parse_env_file(env_path: Path) -> dict[str, str]:
    """Parse key=value pairs from a .env file without executing code."""
    parsed: dict[str, str] = {}
    if not env_path.is_file():
        return parsed
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            parsed[key] = value
    return parsed


def load_settings(env_file: Path | None = None, workspace_root: Path | None = None) -> RainSettings:
    """Load and validate RAIN settings from environment variables and optional .env file."""
    root = (workspace_root or Path.cwd()).resolve()
    env_path = env_file if env_file is not None else root / ".env"
    file_values = _parse_env_file(env_path)

    def _get(name: str, default: str | None = None) -> str | None:
        return os.environ.get(name, file_values.get(name, default))

    payload: dict[str, object] = {
        "workspace_root": _get("RAIN_WORKSPACE_ROOT", str(root)),
    }
    mapping = {
        "RAIN_ENV": "env",
        "RAIN_LOG_LEVEL": "log_level",
        "RAIN_LOG_FORMAT": "log_format",
        "RAIN_LOG_DIR": "log_dir",
        "RAIN_PROJECTS_DIR": "projects_dir",
        "RAIN_CACHE_DIR": "cache_dir",
        "RAIN_MODELS_DIR": "models_dir",
        "RAIN_EXECUTION_PROFILE": "execution_profile",
        "RAIN_ALLOW_EXTERNAL_SERVICES": "allow_external_services",
        "RAIN_ALLOW_AUTO_MODEL_DOWNLOAD": "allow_auto_model_download",
        "RAIN_MAX_PROXY_WIDTH": "max_proxy_width",
        "RAIN_AI_MODE": "ai_mode",
        "RAIN_ALLOW_PAID_API": "allow_paid_api",
        "RAIN_ALLOW_PAID_FALLBACK": "allow_paid_fallback",
        "RAIN_ALLOW_CLOUD_INFERENCE": "allow_cloud_inference",
        "RAIN_ALLOW_LOCAL_INFERENCE": "allow_local_inference",
        "RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD": "allow_external_media_upload",
    }
    for env_key, field_name in mapping.items():
        val = _get(env_key)
        if val is not None:
            payload[field_name] = val

    return RainSettings.model_validate(payload)


def get_credential_presence(env_file: Path | None = None, workspace_root: Path | None = None) -> dict[str, bool]:
    """Return boolean-only availability indicators for configured API keys (never returns values)."""
    root = (workspace_root or Path.cwd()).resolve()
    env_path = env_file if env_file is not None else root / ".env"
    file_values = _parse_env_file(env_path)
    keys = ("GROQ_API_KEY", "GEMINI_API_KEY", "OPENROUTER_API_KEY")
    return {k: bool((os.environ.get(k) or file_values.get(k) or "").strip()) for k in keys}


def get_secret_value(key_name: str, env_file: Path | None = None, workspace_root: Path | None = None) -> str:
    """Retrieve a runtime credential from os.environ or .env without storing it in settings."""
    root = (workspace_root or Path.cwd()).resolve()
    env_path = env_file if env_file is not None else root / ".env"
    file_values = _parse_env_file(env_path)
    return (os.environ.get(key_name) or file_values.get(key_name) or "").strip()
