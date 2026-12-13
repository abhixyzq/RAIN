"""Security tests for path traversal, command injection, network blocking, and source protection."""

from __future__ import annotations

from pathlib import Path

import pytest

from rain.core.security import (
    SecurityViolationError,
    assert_not_source_media,
    sanitize_filter_param,
    validate_local_path,
)
from rain.media.ffmpeg import FfmpegRunner


def test_validate_local_path_blocks_traversal_and_network(tmp_path: Path) -> None:
    with pytest.raises(SecurityViolationError, match="traversal"):
        validate_local_path("../evil.mp4", approved_roots=[tmp_path])

    with pytest.raises(SecurityViolationError, match="Network or protocol URI"):
        validate_local_path("https://example.com/video.mp4")

    with pytest.raises(SecurityViolationError, match="Network or protocol URI"):
        validate_local_path("pipe:0")


def test_ffmpeg_runner_blocks_injection_and_network_args() -> None:
    runner = FfmpegRunner()
    with pytest.raises(SecurityViolationError, match="Control characters"):
        runner.run_ffmpeg(["-i", "in.mp4\nrm -rf /", "-f", "null", "-"], validate_output=False)

    with pytest.raises(SecurityViolationError, match="Network/protocol URI"):
        runner.run_ffmpeg(["-i", "rtmp://evil.invalid/stream", "-f", "null", "-"], validate_output=False)


def test_sanitize_filter_param_rejects_semicolon() -> None:
    with pytest.raises(SecurityViolationError, match="Unsafe control characters"):
        sanitize_filter_param("text=hello;system('calc')")


def test_assert_not_source_media_protects_originals(tmp_path: Path) -> None:
    src = tmp_path / "original.mp4"
    src.write_bytes(b"source")
    with pytest.raises(SecurityViolationError, match="Refusing to overwrite original source media"):
        assert_not_source_media(src, [src])
