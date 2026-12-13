"""Multilingual Creative Intent & Brief extraction (EN / HI / Hinglish)."""

from __future__ import annotations

import re

from rain.ai.gateway import RainCloudGateway
from rain.ai.providers.base import ChatMessage, InferenceRequest
from rain.ai.structured import extract_json_object
from rain.director.schemas import CreativeBrief

_DURATION_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|\s)?(?:sec|second|seconds|s\b)", re.IGNORECASE)
_HINDI_SCRIPT_RE = re.compile(r"[\u0900-\u097F]")
_HINGLISH_WORDS = {"aur", "chahiye", "ke", "liye", "banao", "video", "fast", "hindi", "mein", "karo"}

_UNSUPPORTED_FEATURE_MARKERS: dict[str, tuple[str, ...]] = {
    "Hindi/multilingual TTS narration": ("hindi narration", "voiceover", "voice-over", "narration", "dubbing"),
    "Animated/kinetic typography": ("typography", "animated text", "kinetic text", "titles"),
    "Cinematic color grading / LUTs": ("color grading", "color grade", "lut"),
    "Sophisticated transitions (xfade/wipes)": ("transitions", "transition", "smooth transition", "whip pan"),
    "Professional sound design / SFX": ("sound design", "sfx", "sound effects"),
}


def detect_prompt_languages(prompt: str) -> list[str]:
    langs: list[str] = []
    if _HINDI_SCRIPT_RE.search(prompt):
        langs.append("hi")
    tokens = set(re.findall(r"[a-zA-Z]+", prompt.lower()))
    if len(tokens & _HINGLISH_WORDS) >= 2 and ("hindi" in tokens or "aur" in tokens or "chahiye" in tokens):
        langs.append("hinglish")
    if not langs or re.search(r"[a-zA-Z]{3,}", prompt):
        if "en" not in langs:
            langs.insert(0, "en")
    if "hindi" in prompt.lower() and "hi" not in langs:
        langs.append("hi")
    return langs


def extract_creative_brief_deterministic(prompt: str) -> CreativeBrief:
    """Deterministic multilingual creative brief extraction (zero API calls, never invents claims)."""
    low = prompt.lower()
    langs = detect_prompt_languages(prompt)

    dur_match = _DURATION_RE.search(prompt)
    target_dur = float(dur_match.group(1)) if dur_match else None

    genre = "visual_storytelling"
    if any(k in low for k in ("advertisement", "ad ", "commercial", "product", "promo")):
        genre = "product_advertisement"
    elif any(k in low for k in ("documentary", "docu")):
        genre = "documentary"
    elif any(k in low for k in ("tutorial", "educational", "explainer", "learn")):
        genre = "educational"
    elif any(k in low for k in ("reel", "shorts", "tiktok", "instagram")):
        genre = "social_reel"
    elif "travel" in low:
        genre = "travel"

    pacing = "dynamic"
    if any(k in low for k in ("slow", "calm", "cinematic slow")):
        pacing = "slow"
    elif any(k in low for k in ("fast", "energetic", "high energy", "rapid")):
        pacing = "fast"

    explicit_reqs: list[str] = []
    if target_dur is not None:
        explicit_reqs.append(f"Target duration: {target_dur}s")
    if "only the available" in low or "only my original" in low or "do not use external" in low:
        explicit_reqs.append("Use only user-provided local footage (no external assets)")
    if "hook" in low:
        explicit_reqs.append("Start with a strong visual hook")

    prefs: list[str] = []
    if "cinematic" in low:
        prefs.append("Cinematic visual style")
    if "dynamic pacing" in low or "energetic" in low:
        prefs.append("Dynamic/energetic pacing")

    unsupported: list[str] = []
    for feat_label, markers in _UNSUPPORTED_FEATURE_MARKERS.items():
        if any(m in low for m in markers):
            unsupported.append(feat_label)

    return CreativeBrief(
        raw_prompt=prompt,
        detected_languages=langs,
        primary_objective=prompt.strip()[:240],
        genre=genre,
        target_duration_seconds=target_dur,
        visual_style="cinematic" if "cinematic" in low else "natural",
        emotional_tone="energetic" if any(k in low for k in ("energetic", "premium", "dynamic")) else "engaging",
        pacing_preference=pacing,
        voice_preference="Hindi narration" if "hindi" in low and "narration" in low else None,
        typography_preference="elegant typography" if "typography" in low else None,
        transition_preference="smooth transitions" if "transition" in low else None,
        color_preference="cinematic color grading" if "color grad" in low else None,
        explicit_requirements=explicit_reqs,
        user_preferences=prefs,
        ai_inferred_suggestions=["Group shots by visual progression: hook -> body -> closing shot."],
        technical_constraints=["Zero mandatory paid runtime cost", "Non-destructive timeline"],
        unsupported_requirements=unsupported,
        allow_external_assets=False,
    )


def extract_creative_brief_with_ai(
    prompt: str,
    gateway: RainCloudGateway,
    candidates: list[tuple[str, str]],
) -> CreativeBrief:
    """Enhance deterministic brief with authorized free-tier cloud AI without losing explicit constraints."""
    base = extract_creative_brief_deterministic(prompt)
    req = InferenceRequest(
        model_id=candidates[0][1],
        system_instruction=(
            "Extract a CreativeBrief JSON from the user's request. Never invent product facts or marketing claims. "
            "Preserve all unsupported_requirements. Return ONLY JSON with keys: primary_objective, genre, "
            "intended_audience, target_platform, visual_style, emotional_tone, ai_inferred_suggestions."
        ),
        messages=[ChatMessage(role="user", content=prompt)],
        json_schema={"type": "object"},
        temperature=0.1,
        max_tokens=500,
    )
    gw_res = gateway.execute_with_failover(candidates, req, project_id="intent", use_cache=True)
    data = extract_json_object(gw_res.response.content)
    return base.model_copy(
        update={
            "primary_objective": str(data.get("primary_objective") or base.primary_objective),
            "genre": str(data.get("genre") or base.genre),
            "intended_audience": str(data.get("intended_audience") or base.intended_audience),
            "target_platform": str(data.get("target_platform") or base.target_platform),
            "visual_style": str(data.get("visual_style") or base.visual_style),
            "emotional_tone": str(data.get("emotional_tone") or base.emotional_tone),
            "ai_inferred_suggestions": [str(x) for x in (data.get("ai_inferred_suggestions") or base.ai_inferred_suggestions)],
        }
    )
