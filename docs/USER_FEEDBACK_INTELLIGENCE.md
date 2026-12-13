# User Feedback Intelligence (`quality_cache.py` & `schemas.py`)

**Version:** RAIN v0.12.0

## Scoped Feedback Tracking

`UserFeedback` records (`feedback_id`, `project_id`, `feedback_text`, `target_aspect`, `resolved`) are stored per `project_id` in `QualityHistoryStore` so user revision requests remain auditable and isolated from other projects.
