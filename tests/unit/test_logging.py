"""Unit tests for RAIN structured logging and secret redaction."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from rain.core.config import LogFormat, RainSettings
from rain.core.logging import JsonLogFormatter, configure_logging, redact_secrets


def test_redact_secrets_masks_tokens() -> None:
    raw = "Connecting with api_key=sk-1234567890abcdef and token: mysecretvalue"
    masked = redact_secrets(raw)
    assert "sk-1234567890abcdef" not in masked
    assert "mysecretvalue" not in masked
    assert "***REDACTED***" in masked


def test_json_log_formatter_produces_valid_json() -> None:
    formatter = JsonLogFormatter()
    record = logging.LogRecord(
        name="rain.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Loaded config with token=abcdef12345",
        args=(),
        exc_info=None,
    )
    parsed = json.loads(formatter.format(record))
    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "rain.test"
    assert "abcdef12345" not in parsed["message"]
    assert "***REDACTED***" in parsed["message"]


def test_configure_logging_writes_log_file(tmp_path: Path) -> None:
    settings = RainSettings(workspace_root=tmp_path, log_format=LogFormat.JSON)
    logger = configure_logging(settings, log_to_file=True)
    logger.info("Phase 01 log test")
    for handler in list(logger.handlers):
        handler.flush()
        handler.close()
        logger.removeHandler(handler)

    log_file = settings.log_dir / "rain.log"
    assert log_file.is_file()
    content = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(content) >= 1
    entry = json.loads(content[-1])
    assert entry["message"] == "Phase 01 log test"
