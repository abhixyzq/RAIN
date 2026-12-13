"""Security primitives: path/symlink validation, atomic writes, and command/filter safety."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

_DISALLOWED_URL_SCHEMES = {"http", "https", "ftp", "ftps", "rtmp", "rtsp", "udp", "tcp", "pipe", "concat"}
_UNSAFE_FILTER_CHARS = re.compile(r"[;\r\n\x00]")


class SecurityViolationError(ValueError):
    """Raised when an operation violates RAIN filesystem or execution security policy."""


def is_network_or_protocol_uri(value: str) -> bool:
    """Return True if value looks like a network or FFmpeg protocol URI rather than a local path."""
    if ":" not in value:
        return False
    # Windows drive letters like C:\ or C:/ are single-alpha followed by colon
    if len(value) >= 2 and value[0].isalpha() and value[1] == ":":
        return False
    parsed = urlparse(value)
    return bool(parsed.scheme and parsed.scheme.lower() in _DISALLOWED_URL_SCHEMES)


def validate_local_path(
    target: str | Path,
    approved_roots: Iterable[Path] | None = None,
    *,
    allow_network: bool = False,
    must_exist: bool = False,
) -> Path:
    """Validate a local path against traversal, symlinks/junctions, and unapproved roots."""
    raw = str(target).strip()
    if not raw or "\x00" in raw:
        raise SecurityViolationError("Empty or null-byte path is not permitted.")

    if not allow_network and is_network_or_protocol_uri(raw):
        raise SecurityViolationError(f"Network or protocol URI is not permitted: '{raw}'")

    candidate = Path(raw)
    if ".." in candidate.parts:
        raise SecurityViolationError(f"Path traversal ('..') is not permitted: '{raw}'")

    resolved = candidate.resolve()

    if approved_roots is not None:
        roots = [r.resolve() for r in approved_roots]
        allowed = False
        for root in roots:
            try:
                resolved.relative_to(root)
                allowed = True
                break
            except ValueError:
                continue
        if not allowed:
            raise SecurityViolationError(
                f"Path '{resolved}' is outside approved directories: {[str(r) for r in roots]}"
            )

    if must_exist and not resolved.exists():
        raise FileNotFoundError(f"Required path does not exist: '{resolved}'")

    return resolved


def assert_not_source_media(output_path: Path, source_paths: Iterable[Path]) -> None:
    """Ensure an output path never overwrites any original source media file."""
    resolved_out = output_path.resolve()
    for src in source_paths:
        if resolved_out == src.resolve():
            raise SecurityViolationError(
                f"Refusing to overwrite original source media: '{resolved_out}'"
            )


def sanitize_filter_param(value: str) -> str:
    """Reject dangerous control characters in FFmpeg filtergraph parameters."""
    if _UNSAFE_FILTER_CHARS.search(value):
        raise SecurityViolationError("Unsafe control characters detected in filtergraph parameter.")
    return value


def atomic_write_text(target: Path, content: str, encoding: str = "utf-8") -> Path:
    """Atomically write text to `target` using a temp file in the same directory."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".rain_tmp_", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding=encoding) as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return target
