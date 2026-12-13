"""Multilingual Text Normalization & Pronunciation Overrides (Hindi, English, Hinglish)."""

from __future__ import annotations

import re

_CURRENCY_RE = re.compile(r"(₹|Rs\.?|\$)\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
_ABBREV_MAP: dict[str, str] = {
    "AI": "A I",
    "FPS": "frames per second",
    "4K": "four K",
    "1080p": "ten eighty p",
    "kg": "kilograms",
    "ml": "milliliters",
    "cm": "centimeters",
}


def normalize_multilingual_text(
    text: str,
    *,
    language: str = "en",
    pronunciation_overrides: dict[str, str] | None = None,
) -> str:
    """Normalize currency, abbreviations, and custom pronunciations without translating preserved brand names."""
    out = text.strip()

    def _cur_repl(m: re.Match[str]) -> str:
        sym, val = m.group(1), m.group(2)
        unit = "rupees" if sym in {"₹", "Rs", "Rs.", "rs", "rs."} else "dollars"
        return f"{val} {unit}"

    out = _CURRENCY_RE.sub(_cur_repl, out)
    if pronunciation_overrides:
        for src, tgt in pronunciation_overrides.items():
            out = re.sub(rf"\b{re.escape(src)}\b", tgt, out)

    for abbr, spoken in _ABBREV_MAP.items():
        out = re.sub(rf"\b{re.escape(abbr)}\b", spoken, out)

    # Collapse whitespace cleanly while preserving Devanagari Unicode
    return re.sub(r"\s+", " ", out).strip()


def estimate_speaking_duration_seconds(text: str, *, words_per_minute: float = 140.0) -> float:
    """Estimate speaking duration before synthesis (~140 wpm default)."""
    words = [w for w in text.split() if w.strip()]
    return round(max(0.5, (len(words) / max(60.0, words_per_minute)) * 60.0), 2)
