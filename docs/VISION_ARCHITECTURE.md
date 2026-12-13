# RAIN — Vision Architecture (Phase 04)

`rain.vision` provides RAIN's modular, hardware-aware footage understanding and cinematography intelligence engine:
- **Deterministic Local Core (No Cloud Required):** `frame_extractor.py`, `scene_detector.py`, `quality_analyzer.py`, `motion_analyzer.py`, `shot_analyzer.py`, `audio_analyzer.py`, `reference_analyzer.py`.
- **Persistence & Job Control:** `footage_index.py` (SQLite knowledge index + hybrid search + shot ranking) and `jobs.py` (`AnalysisJobEngine`).
- **Privacy-Gated Multimodal Extensions:** `privacy_gateway.py`, `semantic_analyzer.py`, `object_analyzer.py`, `text_analyzer.py`, `transcript_analyzer.py`.
