# Advanced Timeline Operations (`rain.timeline.operations`)

`TimelineEditor` executes all mutations transactionally with full undo/redo snapshots and timeline validation.

## Phase 06 Operations

- **Track Controls:** `set_track_state(track_id, locked=..., visible=..., muted=..., solo=...)`
- **Clip Management:** `duplicate_clip`, `link_clips`, `unlink_clip`
- **Professional Edit Modes:**
  - `ripple_edit` (adjusts clip out-point and shifts downstream clips)
  - `roll_edit` (moves edit point between adjacent clips without changing total duration)
  - `slip_edit` (shifts source in/out window while preserving timeline position)
  - `slide_edit` (shifts clip along track)
  - `insert_edit` (pushes downstream clips forward)
  - `overwrite_edit` (replaces overlapping region on track)
  - `lift_edit` (removes clip leaving a gap)
  - `extract_edit` (removes clip and closes gap)
- **Gap & Snap Helpers:** `close_gaps(track_id)`, `snap_time(timeline, candidate, threshold_seconds=0.1)`
