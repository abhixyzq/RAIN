# RAIN — Creative Intent Engine

`rain.director.intent_engine` extracts `CreativeBrief` from English, Hindi, and Hinglish instructions while strictly separating:
- `explicit_requirements` vs `user_preferences` vs `ai_inferred_suggestions` vs `technical_constraints` vs `unsupported_requirements`.
- Never invents product facts or marketing claims, and supports optional AI enrichment via `RainCloudGateway`.
