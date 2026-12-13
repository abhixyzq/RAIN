"""RAIN Voice Director — Prompt-to-Voice-Direction Translation."""

from __future__ import annotations

from pydantic import BaseModel


class VoiceDirectionSpec(BaseModel):
    """Typed voice direction specification."""

    language: str = "en"
    tone: str = "neutral"
    speed: float = 1.0
    pause_between_sentences_sec: float = 0.25
    recommended_voice_id: str = "kokoro_en_af_bella"
    notes: list[str] = []


def parse_voice_direction(prompt: str) -> VoiceDirectionSpec:
    """Translate a natural-language voice prompt into a typed VoiceDirectionSpec."""
    low = prompt.lower()
    lang = "en"
    voice_id = "kokoro_en_af_bella"
    if "hinglish" in low:
        lang = "hinglish"
        voice_id = "indic_parler_hi_rohit"
    elif "hindi" in low:
        lang = "hi"
        voice_id = "indic_parler_hi_rohit"

    tone = "neutral"
    if "calm" in low or "premium" in low:
        tone = "calm"
    elif "energetic" in low or "commercial" in low:
        tone = "energetic"

    speed = 1.0
    if "slower" in low or "slow" in low:
        speed = 0.9
    elif "fast" in low or "energetic" in low:
        speed = 1.08

    pause = 0.45 if "pause" in low else 0.25
    notes = [
        "Expressive emotional delivery depends on the selected TTS model; basic pitch shifts are never labeled as genuine emotional synthesis."
    ]
    return VoiceDirectionSpec(
        language=lang,
        tone=tone,
        speed=speed,
        pause_between_sentences_sec=pause,
        recommended_voice_id=voice_id,
        notes=notes,
    )
