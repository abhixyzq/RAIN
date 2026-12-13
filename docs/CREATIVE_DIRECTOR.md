# RAIN — Creative Director Architecture (Phase 05)

`rain.director` connects RAIN Vision (`rain.vision`) and RAIN AI (`rain.ai`) to RAIN Timeline (`rain.timeline`) and RAIN Render (`rain.render`) via:
1. Multilingual `CreativeBrief` extraction (`intent_engine.py`)
2. Adaptable `CreativeStrategy` generation & ranking (`creative_strategy.py`)
3. Footage-grounded storytelling & shot composition (`storytelling.py`)
4. Grounded `Storyboard` + JSON/Markdown/HTML export (`storyboard.py`)
5. Capability-aware `EditingPlan` compilation (`plan_compiler.py`)
6. Transactional execution, prompt revisions, and layered Critic (`execution_engine.py`, `revision_engine.py`, `creative_critic.py`).
