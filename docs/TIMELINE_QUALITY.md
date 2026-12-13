# Timeline Quality (`inspector.py` & `rain.timeline`)

**Version:** RAIN v0.12.0

## Timeline & Continuity Checks

- Duration compliance verified against `expected_duration_sec` with explicit `duration_tolerance_sec`.
- Timeline transition and clip bounds validated via `rain.timeline.operations.TimelineEditor` and `QualityInspectionRequest`.
- Non-destructive repairs mutate only cloned timeline state and write to separate revision outputs.
