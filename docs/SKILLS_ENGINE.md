# RAIN — Skills Engine

`rain.ai.skills` provides a declarative, framework-independent skill registry (`SkillDefinition` + `SkillRegistry`):
- Discovers local `.skill.json` manifests without executing arbitrary scripts inside skill packages.
- Validates each skill's `required_tools` against the active `ToolRegistry`.
- Ships 5 initial skills:
  1. `rain.skill.project_analysis` (`verified` — deterministic read-only tools)
  2. `rain.skill.media_inventory_analysis` (`verified` — deterministic read-only tools)
  3. `rain.skill.timeline_understanding` (`unverified` — requires AI inference)
  4. `rain.skill.editing_intent_extraction` (`unverified` — requires AI inference)
  5. `rain.skill.resource_aware_model_selection` (`verified` — deterministic routing)
