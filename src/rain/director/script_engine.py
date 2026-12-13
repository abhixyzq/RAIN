"""Multilingual Script Engine (EN / HI / Hinglish) prepared for future RAIN Voice."""

from __future__ import annotations

from rain.ai.gateway import RainCloudGateway
from rain.ai.providers.base import ChatMessage, InferenceRequest
from rain.ai.structured import extract_json_object
from rain.director.schemas import CreativeBrief, ScriptDocument, ScriptScene, Storyboard


def estimate_speaking_seconds(text: str, *, words_per_second: float = 2.3) -> float:
    """Estimate speaking duration from word count (never claims exact TTS timing)."""
    words = [w for w in text.strip().split() if w]
    return round(len(words) / words_per_second, 2) if words else 0.0


def generate_script_from_storyboard(
    brief: CreativeBrief,
    storyboard: Storyboard,
    *,
    gateway: RainCloudGateway | None = None,
    candidates: list[tuple[str, str]] | None = None,
) -> ScriptDocument:
    """Generate a structured script grounded in storyboard scenes (never invents product claims)."""
    lang = "hi" if "hi" in brief.detected_languages else ("hinglish" if "hinglish" in brief.detected_languages else "en")

    if gateway and candidates:
        req = InferenceRequest(
            model_id=candidates[0][1],
            system_instruction=(
                f"Write a short {lang} video script for {len(storyboard.scenes)} scenes. "
                "Do NOT invent product prices, certifications, or fake claims. Return ONLY JSON: "
                '{"title": "...", "scenes": [{"scene_id": "...", "narration_text": "...", '
                '"on_screen_text": "...", "emotional_direction": "..."}]}'
            ),
            messages=[ChatMessage(role="user", content=f"Brief: {brief.primary_objective}\nScenes: {[s.scene_id for s in storyboard.scenes]}")],
            json_schema={"type": "object"},
            temperature=0.3,
            max_tokens=700,
        )
        try:
            gw_res = gateway.execute_with_failover(candidates, req, project_id=storyboard.project_id, use_cache=True)
            data = extract_json_object(gw_res.response.content)
            scenes: list[ScriptScene] = []
            for idx, sb_sc in enumerate(storyboard.scenes):
                raw_sc = (data.get("scenes") or [])[idx] if idx < len(data.get("scenes") or []) else {}
                narr = str(raw_sc.get("narration_text") or "")
                scenes.append(
                    ScriptScene(
                        scene_id=sb_sc.scene_id,
                        narration_text=narr,
                        language=lang,
                        on_screen_text=str(raw_sc.get("on_screen_text") or ""),
                        visual_direction=sb_sc.visual_direction,
                        estimated_speaking_seconds=estimate_speaking_seconds(narr),
                        emotional_direction=str(raw_sc.get("emotional_direction") or brief.emotional_tone),
                    )
                )
            return ScriptDocument(
                title=str(data.get("title") or storyboard.title),
                language=lang,
                scenes=scenes,
                total_estimated_seconds=round(sum(s.estimated_speaking_seconds for s in scenes), 2),
            )
        except Exception:
            pass

    # Deterministic structured script fallback
    scenes = []
    for idx, sb_sc in enumerate(storyboard.scenes, start=1):
        narr = f"Scene {idx}: {sb_sc.narrative_objective}." if lang == "en" else f"दृश्य {idx}: {sb_sc.narrative_objective}।"
        scenes.append(
            ScriptScene(
                scene_id=sb_sc.scene_id,
                narration_text=narr,
                language=lang,
                visual_direction=sb_sc.visual_direction,
                estimated_speaking_seconds=estimate_speaking_seconds(narr),
                emotional_direction=brief.emotional_tone,
            )
        )
    return ScriptDocument(
        title=storyboard.title,
        language=lang,
        scenes=scenes,
        total_estimated_seconds=round(sum(s.estimated_speaking_seconds for s in scenes), 2),
    )
