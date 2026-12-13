# Typography Quality (`inspector.py` & `repair_planner.py`)

**Version:** RAIN v0.12.0

## Safe-Area & Overlay Checks

- `SAFE_AREA_VIOLATION` detects off-margin `text_overlay` parameters on timeline clips.
- `clamp_text_to_safe_area` clamps overlay coordinates/positions within broadcast-safe margins during automated repair.
