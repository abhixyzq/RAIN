"""Multilingual Dubbing Alignment Foundation (Audio Timing Only, No Fake Lip-Sync)."""

from __future__ import annotations

from rain.voice.pronunciation import estimate_speaking_duration_seconds, normalize_multilingual_text
from rain.voice.schemas import DubbingPlan, NarrationSegment


def build_dubbing_plan(
    *,
    project_id: str,
    source_language: str,
    target_language: str,
    translated_lines: list[tuple[str, float, float, str]],  # (scene_id, start_sec, dur_sec, text)
) -> DubbingPlan:
    """Construct a timing-aligned dubbing plan without claiming visual lip-sync."""
    lang = target_language if target_language in {"en", "hi", "hinglish"} else "en"
    segs: list[NarrationSegment] = []
    for sid, st, dur, txt in translated_lines:
        norm = normalize_multilingual_text(txt, language=lang)
        est = estimate_speaking_duration_seconds(norm)
        segs.append(
            NarrationSegment(
                scene_id=sid,
                text=txt,
                normalized_text=norm,
                language=lang,
                target_start_sec=st,
                target_duration_sec=dur,
                estimated_speaking_sec=est,
            )
        )
    return DubbingPlan(
        project_id=project_id,
        source_language=source_language,
        target_language=target_language,
        segments=segs,
        lip_sync_visual_enabled=False,
    )
