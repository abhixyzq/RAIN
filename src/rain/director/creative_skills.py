"""Reusable declarative Creative Skills extending RAIN Skills Engine."""

from __future__ import annotations

from rain.ai.skills import SkillDefinition, SkillRegistry


def creative_director_skills() -> list[SkillDefinition]:
    """Return 11 adaptable creative direction skills (no rigid templates, no arbitrary scripts)."""
    specs = [
        ("rain.skill.creative.advertisement", "Advertisement Planning", ["product_advertisement"]),
        ("rain.skill.creative.cinematic_montage", "Cinematic Montage Planning", ["cinematic_montage"]),
        ("rain.skill.creative.documentary", "Documentary Planning", ["documentary"]),
        ("rain.skill.creative.educational", "Educational Video Planning", ["educational"]),
        ("rain.skill.creative.product_shots", "Product-Focused Shot Selection", ["shot_selection"]),
        ("rain.skill.creative.opening_hook", "Opening Hook Development", ["hook_design"]),
        ("rain.skill.creative.visual_storytelling", "Visual Storytelling", ["visual_storytelling"]),
        ("rain.skill.creative.pacing_design", "Pacing Design", ["pacing"]),
        ("rain.skill.creative.storyboard", "Storyboard Construction", ["storyboard"]),
        ("rain.skill.creative.continuity_review", "Creative Continuity Review", ["continuity"]),
        ("rain.skill.creative.brand_review", "Brand Consistency Review", ["brand_review"]),
    ]
    return [
        SkillDefinition(
            skill_id=sid,
            name=name,
            purpose=f"Adaptable creative principles for {name.lower()} grounded in real footage.",
            supported_task_types=tasks,
            required_tools=["rain.project.settings", "rain.vision.list_analyzed", "rain.vision.search_scenes"],
            requires_ai_inference=False,
            verification_status="verified",
        )
        for sid, name, tasks in specs
    ]


def register_creative_skills(registry: SkillRegistry) -> SkillRegistry:
    for skill in creative_director_skills():
        registry.register(skill)
    return registry
