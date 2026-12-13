"""OCR & Landmark Capability Inspection + Untrusted Text Sanitization."""

from __future__ import annotations

import importlib.util
import re

from rain.visual.schemas import OcrObservation

_INJECTION_RE = re.compile(r"(ignore\s+previous|system\s*:|<\s*script|;\s*rm\s|&&|\|\|)", re.IGNORECASE)


def sanitize_ocr_text(raw_text: str) -> str:
    """Treat recognized on-screen text as untrusted data and strip control/injection patterns."""
    cleaned = "".join(ch for ch in raw_text if ch.isprintable() and ch not in {"\x00", ";", "|", "$"})
    cleaned = _INJECTION_RE.sub("[REDACTED_UNTRUSTED_DIRECTIVE]", cleaned)
    return cleaned.strip()


def get_ocr_status() -> dict[str, object]:
    """Dynamically check installed OCR runtimes without claiming unverified Hindi/English OCR."""
    has_rapid = importlib.util.find_spec("rapidocr_onnxruntime") is not None
    has_tess = importlib.util.find_spec("pytesseract") is not None
    has_mp = importlib.util.find_spec("mediapipe") is not None
    return {
        "rapidocr_onnxruntime_installed": has_rapid,
        "pytesseract_installed": has_tess,
        "mediapipe_installed": has_mp,
        "english_ocr_status": "VERIFIED" if (has_rapid or has_tess) else "UNVERIFIED",
        "hindi_ocr_status": "UNVERIFIED",
        "landmarks_status": "VERIFIED" if has_mp else "UNVERIFIED",
    }


def make_ocr_observation(
    *,
    asset_id: str,
    timestamp_sec: float,
    raw_text: str,
    backend: str,
    confidence: float = 0.0,
    language_hint: str = "unknown",
) -> OcrObservation:
    """Construct a sanitized, untrusted-flagged OCR observation."""
    return OcrObservation(
        asset_id=asset_id,
        timestamp_sec=timestamp_sec,
        text=sanitize_ocr_text(raw_text),
        language_hint=language_hint,
        confidence=confidence,
        backend=backend,
        untrusted_data=True,
    )
