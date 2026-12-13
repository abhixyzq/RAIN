# RAIN — Semantic Footage Search & Shot Ranking

`rain.vision.footage_index.FootageKnowledgeIndex` persists `MediaIntelligenceReport` versions in SQLite per `project_id`:
- Supports hybrid search across metadata, quality scores, shot classifications, objects, OCR text, speech transcripts, and semantic descriptions.
- Every `FootageSearchHit` points to a real `asset_id`, `source_path`, and `[start_seconds, end_seconds]` range.
- `ShotRankingPriorities` supports configurable genre weights (`commercial`, `documentary`, `social_fast`, `cinematic_broll`) and duplicate-scene penalties with explainable `match_reasons`.
