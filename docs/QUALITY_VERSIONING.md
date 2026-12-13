# Quality Versioning & History (`quality_cache.py`)

**Version:** RAIN v0.12.0

## SQLite Persistence

`QualityHistoryStore(db_path)` persists `FinalQualityReport` and `UserFeedback` records in project-isolated SQLite tables (`quality_reports`, `user_feedback`) with strict path validation (`validate_local_path`).
