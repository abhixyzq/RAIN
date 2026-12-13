# RAIN — Multimodal Intelligence

`rain.vision.semantic_analyzer.SemanticVisualAnalyzer` defines the privacy-gated interface to Gemini's eligible free-tier multimodal models (`gemini-3.5-flash-lite`). All image/video transfers are **BLOCKED** by default (`RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false`) and require explicit scoped authorization via `MultimodalPrivacyGateway`.
