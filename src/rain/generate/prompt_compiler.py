"""Generative Prompt Compiler (English, Hindi, Hinglish -> Validated GenerationRequest)."""

from __future__ import annotations

from rain.generate.schemas import (
    AudioGenerationSpec,
    GenerationRequest,
    ImageGenerationSpec,
    VideoGenerationSpec,
)


def compile_generation_prompt(
    prompt: str,
    *,
    project_id: str,
    modality: str = "BACKGROUND_GENERATION",
    width: int = 1920,
    height: int = 1080,
    duration_seconds: float = 5.0,
    seed: int = 42,
) -> GenerationRequest:
    """Translate natural-language creative direction into a sanitized, typed GenerationRequest."""
    low = prompt.lower()
    primary = (20, 28, 46)
    accent = (240, 195, 65)
    if "dark" in low or "dramatic" in low:
        primary = (10, 14, 22)
        accent = (180, 145, 60)
    elif "warm" in low or "gold" in low:
        primary = (42, 28, 16)
        accent = (250, 205, 80)
    elif "cool" in low or "blue" in low or "tech" in low:
        primary = (14, 30, 56)
        accent = (80, 190, 255)

    clean_prompt = prompt.strip()[:400]
    if modality in {"TEXT_TO_IMAGE", "BACKGROUND_GENERATION", "PROCEDURAL_GENERATION"}:
        return GenerationRequest(
            project_id=project_id,
            modality=modality,  # type: ignore[arg-type]
            image_spec=ImageGenerationSpec(
                prompt=clean_prompt,
                width=width,
                height=height,
                seed=seed,
                primary_rgb=primary,
                accent_rgb=accent,
            ),
        )
    if modality in {"TEXT_TO_VIDEO", "IMAGE_TO_VIDEO"}:
        return GenerationRequest(
            project_id=project_id,
            modality=modality,  # type: ignore[arg-type]
            video_spec=VideoGenerationSpec(
                prompt=clean_prompt,
                width=width,
                height=height,
                duration_seconds=duration_seconds,
                seed=seed,
                primary_rgb=primary,
                accent_rgb=accent,
            ),
        )
    return GenerationRequest(
        project_id=project_id,
        modality="AUDIO_GENERATION",
        audio_spec=AudioGenerationSpec(prompt=clean_prompt, duration_seconds=duration_seconds),
    )
