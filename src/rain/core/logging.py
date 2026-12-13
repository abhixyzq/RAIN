"""Structured logging with secret redaction for RAIN."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rain.core.config import LogFormat, RainSettings

_SECRET_PATTERN = re.compile(
    r"(?i)(api[_-]?key|token|secret|password|bearer)\s*[:=]\s*['\"]?([A-Za-z0-9._\-]{6,})['\"]?"
)
_RAW_KEY_PREFIX_PATTERN = re.compile(r"\b(gsk_[A-Za-z0-9]{12,}|AIza[A-Za-z0-9_\-]{16,}|sk-or-v1-[A-Za-z0-9]{16,})\b")


def redact_secrets(text: str) -> str:
    """Mask potential credentials or tokens before writing log records."""
    masked = _SECRET_PATTERN.sub(lambda m: f"{m.group(1)}=***REDACTED***", text)
    return _RAW_KEY_PREFIX_PATTERN.sub("***REDACTED_API_KEY***", masked)


class RedactingFilter(logging.Filter):
    """Logging filter that redacts credential-like patterns in messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        return True


class JsonLogFormatter(logging.Formatter):
    """Format log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
            "module": record.module,
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(settings: RainSettings, log_to_file: bool = True) -> logging.Logger:
    """Configure the root `rain` logger according to validated settings."""
    logger = logging.getLogger("rain")
    logger.setLevel(getattr(logging, settings.log_level))
    logger.handlers.clear()
    logger.propagate = False

    redactor = RedactingFilter()
    if settings.log_format == LogFormat.JSON:
        formatter: logging.Formatter = JsonLogFormatter()
    else:
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(redactor)
    logger.addHandler(stream_handler)

    if log_to_file:
        try:
            settings.log_dir.mkdir(parents=True, exist_ok=True)
            log_file: Path = settings.log_dir / "rain.log"
            file_handler = logging.FileHandler(log_file, encoding="utf-8")
            file_handler.setFormatter(JsonLogFormatter())
            file_handler.addFilter(redactor)
            logger.addHandler(file_handler)
        except OSError as exc:
            logger.warning("Could not initialize file logging at %s: %s", settings.log_dir, exc)

    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the `rain` namespace."""
    return logging.getLogger(name if name.startswith("rain") else f"rain.{name}")
