# RAIN — Model Routing

`rain.ai.router.ModelRouter` selects models based on `RoutingTask` requirements and `RoutingPolicy` (`LOCAL_ONLY`, `FREE_ONLY`, `PRIVACY_FIRST`, `QUALITY_FIRST`, `RESOURCE_AWARE`):
- Enforces zero mandatory cost across all policies—even `QUALITY_FIRST` never selects or falls back to a paid provider.
- Checks installation status, privacy constraints, structured-output/tool-calling/vision flags, context length, language support (e.g., `en`, `hi`), and dynamic available RAM (`AIResourceManager.can_fit_model`).
- Produces an explainable `RoutingDecision` listing selection reasons, fallback chain, rejected candidates with exact rejection reasons, or an explicit `blocked=True` report.
