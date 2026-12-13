"""Unit tests for RAIN configuration and path safety."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from rain.core.config import ExecutionProfile, LogFormat, RainSettings, load_settings, resolve_safe_path


def test_default_settings_are_local_first(tmp_path: Path) -> None:
    settings = RainSettings(workspace_root=tmp_path)
    assert settings.allow_external_services is False
    assert settings.allow_auto_model_download is False
    assert settings.execution_profile == ExecutionProfile.AUTO
    assert settings.log_format == LogFormat.JSON
    assert settings.projects_dir == (tmp_path / "projects").resolve()


def test_resolve_safe_path_blocks_traversal(tmp_path: Path) -> None:
    inside = resolve_safe_path(tmp_path, "projects/demo")
    assert inside == (tmp_path / "projects" / "demo").resolve()

    with pytest.raises(ValueError, match="outside approved base directory"):
        resolve_safe_path(tmp_path, "../outside_secret")


def test_invalid_proxy_width_raises_validation_error(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        RainSettings(workspace_root=tmp_path, max_proxy_width=100)


def test_load_settings_reads_env_file_and_respects_env_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "RAIN_ENV=production\nRAIN_LOG_LEVEL=debug\nRAIN_MAX_PROXY_WIDTH=960\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("RAIN_LOG_LEVEL", "WARNING")

    settings = load_settings(env_file=env_file, workspace_root=tmp_path)
    assert settings.env == "production"
    assert settings.log_level == "WARNING"
    assert settings.max_proxy_width == 960
