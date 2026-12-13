"""Narration Script Compiler — Converts ScriptDocument Scenes into Timed NarrationSegments."""

from __future__ import annotations

from rain.director.schemas import ScriptDocument
from rain.voice.pronunciation import estimate_speaking_duration_seconds, normalize_multilingual_text
from rain.voice.schemas import NarrationSegment


def compile_narration_segments(
    script: ScriptDocument,
    *,
    tone: str = "calm",
    pronunciation_overrides: dict[str, str] | None = None,
) -> list[NarrationSegment]:
    """Compile approved script scenes into normalized, timed NarrationSegments."""
    segments: list[NarrationSegment] = []
    cursor = 0.0
    lang = script.language if script.language in {"en", "hi", "hinglish"} else "en"
    for sc in script.scenes:
        raw = sc.narration_text.strip()
        if not raw:
            continue
        norm = normalize_multilingual_text(raw, language=lang, pronunciation_overrides=pronunciation_overrides)
        est = estimate_speaking_duration_seconds(norm)
        target_dur = max(est, getattr(sc, "estimated_duration_sec", est))
        segments.append(
            NarrationSegment(
                scene_id=sc.scene_id,
                text=raw,
                normalized_text=norm,
                language=lang,
                target_start_sec=round(cursor, 3),
                target_duration_sec=round(target_dur, 3),
                estimated_speaking_sec=est,
                tone=tone,
            )
        )
        cursor += target_dur + 0.25
    return segments
