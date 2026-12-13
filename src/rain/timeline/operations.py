"""Transactional, validated timeline editing operations with undo/redo support."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Literal

from rain.timeline.models import (
    Clip,
    Marker,
    MediaReference,
    OperationRecord,
    Project,
    RationalTime,
    TimeRange,
    Timeline,
    Track,
    Transition,
)


class TimelineValidationError(ValueError):
    """Raised when a timeline violates structural or timing constraints."""


def validate_timeline(timeline: Timeline) -> list[str]:
    """Validate timeline structure, clip ranges, overlaps, and transitions. Returns error list."""
    errors: list[str] = []
    seen_track_ids: set[str] = set()
    seen_clip_ids: set[str] = set()

    for track in timeline.tracks:
        if track.id in seen_track_ids:
            errors.append(f"Duplicate track ID: '{track.id}'")
        seen_track_ids.add(track.id)

        clip_map: dict[str, Clip] = {}
        sorted_clips = sorted(track.clips, key=lambda c: c.timeline_start.to_fraction())

        for clip in sorted_clips:
            if clip.id in seen_clip_ids:
                errors.append(f"Duplicate clip ID: '{clip.id}'")
            seen_clip_ids.add(clip.id)
            clip_map[clip.id] = clip

            if clip.source_out <= clip.source_in:
                errors.append(f"Clip '{clip.id}' has invalid source range.")
            if clip.timeline_start.value < 0:
                errors.append(f"Clip '{clip.id}' has negative timeline_start.")

        # Validate transitions on this track
        allowed_overlaps: set[tuple[str, str]] = set()
        for tr in track.transitions:
            if tr.duration.value <= 0:
                errors.append(f"Transition '{tr.id}' must have positive duration.")
                continue
            out_clip = clip_map.get(tr.outgoing_clip_id)
            in_clip = clip_map.get(tr.incoming_clip_id)
            if out_clip is None or in_clip is None:
                errors.append(f"Transition '{tr.id}' references missing clip(s).")
                continue
            if out_clip.timeline_end < in_clip.timeline_start:
                errors.append(
                    f"Transition '{tr.id}' clips '{out_clip.id}' and '{in_clip.id}' have a gap between them."
                )
            overlap_dur = out_clip.timeline_end - in_clip.timeline_start
            if overlap_dur > RationalTime(value=0, rate_num=tr.duration.rate_num, rate_den=tr.duration.rate_den):
                if overlap_dur < tr.duration:
                    errors.append(
                        f"Transition '{tr.id}' duration ({tr.duration.to_seconds()}s) exceeds clip overlap."
                    )
            allowed_overlaps.add((out_clip.id, in_clip.id))

        # Check for invalid clip overlaps on the same track
        for i in range(len(sorted_clips) - 1):
            a = sorted_clips[i]
            b = sorted_clips[i + 1]
            range_a = TimeRange(start=a.timeline_start, duration=a.timeline_duration)
            range_b = TimeRange(start=b.timeline_start, duration=b.timeline_duration)
            if range_a.overlaps(range_b) and (a.id, b.id) not in allowed_overlaps:
                errors.append(
                    f"Invalid overlap on track '{track.name}' between clips '{a.name}' and '{b.name}'."
                )

    return errors


class TimelineEditor:
    """Transactional editor for a RAIN Project with undo/redo stacks."""

    def __init__(self, project: Project) -> None:
        self.project = project
        self._undo_stack: list[str] = []
        self._redo_stack: list[str] = []

    @property
    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo_stack)

    def _apply_transaction(
        self,
        action: str,
        summary: str,
        mutator: Callable[[Project], dict[str, object] | None],
    ) -> Project:
        snapshot = self.project.model_dump_json()
        candidate = Project.model_validate_json(snapshot)
        try:
            details = mutator(candidate) or {}
            tl = candidate.get_active_timeline()
            errors = validate_timeline(tl)
            if errors:
                raise TimelineValidationError("; ".join(errors))
            candidate.project_version += 1
            candidate.updated_at = datetime.now(timezone.utc).isoformat()
            candidate.operation_history.append(
                OperationRecord(action=action, summary=summary, details=details)
            )
        except Exception:
            # Rollback: leave self.project untouched
            raise

        self._undo_stack.append(snapshot)
        self._redo_stack.clear()
        self.project = candidate
        return self.project

    def undo(self) -> Project:
        if not self._undo_stack:
            raise IndexError("Nothing to undo.")
        self._redo_stack.append(self.project.model_dump_json())
        self.project = Project.model_validate_json(self._undo_stack.pop())
        return self.project

    def redo(self) -> Project:
        if not self._redo_stack:
            raise IndexError("Nothing to redo.")
        self._undo_stack.append(self.project.model_dump_json())
        self.project = Project.model_validate_json(self._redo_stack.pop())
        return self.project

    def add_media(self, ref: MediaReference) -> Project:
        def _op(proj: Project) -> dict[str, object]:
            if any(m.asset_id == ref.asset_id for m in proj.media_references):
                return {"asset_id": ref.asset_id, "status": "already_present"}
            proj.media_references.append(ref)
            return {"asset_id": ref.asset_id, "file_path": ref.file_path}

        return self._apply_transaction("add_media", f"Added media '{ref.file_path}'", _op)

    def add_track(
        self,
        name: str,
        kind: Literal["video", "audio", "subtitle", "graphics"],
    ) -> Track:
        created: list[Track] = []

        def _op(proj: Project) -> dict[str, object]:
            tl = proj.get_active_timeline()
            track = Track(name=name, kind=kind, order=len(tl.tracks))
            tl.tracks.append(track)
            created.append(track)
            return {"track_id": track.id, "kind": kind}

        self._apply_transaction("add_track", f"Added {kind} track '{name}'", _op)
        return created[0]

    def _find_track_and_clip(self, proj: Project, track_id: str, clip_id: str) -> tuple[Track, int, Clip]:
        tl = proj.get_active_timeline()
        for track in tl.tracks:
            if track.id == track_id:
                if track.locked:
                    raise TimelineValidationError(f"Track '{track.name}' is locked.")
                for idx, clip in enumerate(track.clips):
                    if clip.id == clip_id:
                        return track, idx, clip
                raise KeyError(f"Clip '{clip_id}' not found on track '{track_id}'.")
        raise KeyError(f"Track '{track_id}' not found.")

    def add_clip(self, track_id: str, clip: Clip) -> Clip:
        def _op(proj: Project) -> dict[str, object]:
            tl = proj.get_active_timeline()
            for track in tl.tracks:
                if track.id == track_id:
                    if track.locked:
                        raise TimelineValidationError(f"Track '{track.name}' is locked.")
                    track.clips.append(clip)
                    return {"track_id": track_id, "clip_id": clip.id}
            raise KeyError(f"Track '{track_id}' not found.")

        self._apply_transaction("add_clip", f"Added clip '{clip.name}'", _op)
        return clip

    def remove_clip(self, track_id: str, clip_id: str) -> Project:
        def _op(proj: Project) -> dict[str, object]:
            track, idx, _ = self._find_track_and_clip(proj, track_id, clip_id)
            track.clips.pop(idx)
            track.transitions = [
                t
                for t in track.transitions
                if t.outgoing_clip_id != clip_id and t.incoming_clip_id != clip_id
            ]
            return {"track_id": track_id, "clip_id": clip_id}

        return self._apply_transaction("remove_clip", f"Removed clip '{clip_id}'", _op)

    def move_clip(self, track_id: str, clip_id: str, new_start: RationalTime) -> Project:
        def _op(proj: Project) -> dict[str, object]:
            _, _, clip = self._find_track_and_clip(proj, track_id, clip_id)
            clip.timeline_start = new_start
            return {"clip_id": clip_id, "new_start_sec": new_start.to_seconds()}

        return self._apply_transaction("move_clip", f"Moved clip '{clip_id}'", _op)

    def split_clip(self, track_id: str, clip_id: str, split_at_timeline: RationalTime) -> tuple[Clip, Clip]:
        pair: list[Clip] = []

        def _op(proj: Project) -> dict[str, object]:
            track, idx, clip = self._find_track_and_clip(proj, track_id, clip_id)
            if split_at_timeline <= clip.timeline_start or split_at_timeline >= clip.timeline_end:
                raise TimelineValidationError("Split point must lie strictly inside the clip's timeline range.")

            offset_timeline = split_at_timeline - clip.timeline_start
            offset_source = RationalTime.from_seconds(
                offset_timeline.to_fraction() * clip.speed_fraction()
                if hasattr(clip, "speed_fraction")
                else offset_timeline.to_fraction() * __import__("fractions").Fraction(str(clip.speed)),
                clip.source_in.rate_num,
                clip.source_in.rate_den,
            )
            split_source = clip.source_in + offset_source
            if split_source <= clip.source_in or split_source >= clip.source_out:
                raise TimelineValidationError("Split point collapses source range.")

            left = clip.model_copy(deep=True)
            left.source_out = split_source

            right = clip.model_copy(deep=True)
            right.id = __import__("uuid").uuid4().hex
            right.name = f"{clip.name} (Part 2)"
            right.source_in = split_source
            right.timeline_start = split_at_timeline

            track.clips[idx] = left
            track.clips.insert(idx + 1, right)
            pair.extend([left, right])
            return {"left_id": left.id, "right_id": right.id, "split_sec": split_at_timeline.to_seconds()}

        self._apply_transaction("split_clip", f"Split clip '{clip_id}'", _op)
        return pair[0], pair[1]

    def trim_clip(
        self,
        track_id: str,
        clip_id: str,
        *,
        new_source_in: RationalTime | None = None,
        new_source_out: RationalTime | None = None,
    ) -> Project:
        def _op(proj: Project) -> dict[str, object]:
            _, _, clip = self._find_track_and_clip(proj, track_id, clip_id)
            if new_source_in is not None:
                clip.source_in = new_source_in
            if new_source_out is not None:
                clip.source_out = new_source_out
            if clip.source_out <= clip.source_in:
                raise TimelineValidationError("Trimmed source_out must be greater than source_in.")
            return {"clip_id": clip_id}

        return self._apply_transaction("trim_clip", f"Trimmed clip '{clip_id}'", _op)

    def reorder_clips(self, track_id: str, ordered_clip_ids: list[str]) -> Project:
        """Reorder clips sequentially (ripple) starting from t=0 according to `ordered_clip_ids`."""

        def _op(proj: Project) -> dict[str, object]:
            tl = proj.get_active_timeline()
            target_track = next((t for t in tl.tracks if t.id == track_id), None)
            if target_track is None:
                raise KeyError(f"Track '{track_id}' not found.")
            if target_track.locked:
                raise TimelineValidationError(f"Track '{target_track.name}' is locked.")
            by_id = {c.id: c for c in target_track.clips}
            if set(ordered_clip_ids) != set(by_id.keys()) or len(ordered_clip_ids) != len(target_track.clips):
                raise TimelineValidationError("ordered_clip_ids must contain exact set of clip IDs on track.")

            cursor = RationalTime(value=0, rate_num=tl.frame_rate_num, rate_den=tl.frame_rate_den)
            reordered: list[Clip] = []
            for cid in ordered_clip_ids:
                c = by_id[cid]
                c.timeline_start = cursor
                cursor = cursor + c.timeline_duration
                reordered.append(c)
            target_track.clips = reordered
            return {"track_id": track_id, "order": ordered_clip_ids}

        return self._apply_transaction("reorder_clips", f"Reordered {len(ordered_clip_ids)} clips", _op)

    def set_clip_speed(self, track_id: str, clip_id: str, speed: float) -> Project:
        def _op(proj: Project) -> dict[str, object]:
            if speed <= 0 or speed > 16.0:
                raise TimelineValidationError("Speed must be in (0, 16.0].")
            _, _, clip = self._find_track_and_clip(proj, track_id, clip_id)
            clip.speed = speed
            return {"clip_id": clip_id, "speed": speed}

        return self._apply_transaction("set_clip_speed", f"Set clip speed to {speed}x", _op)

    def set_clip_volume(self, track_id: str, clip_id: str, volume: float) -> Project:
        def _op(proj: Project) -> dict[str, object]:
            if volume < 0 or volume > 4.0:
                raise TimelineValidationError("Volume must be in [0.0, 4.0].")
            _, _, clip = self._find_track_and_clip(proj, track_id, clip_id)
            clip.volume = volume
            return {"clip_id": clip_id, "volume": volume}

        return self._apply_transaction("set_clip_volume", f"Set clip volume to {volume}", _op)

    def set_clip_opacity(self, track_id: str, clip_id: str, opacity: float) -> Project:
        def _op(proj: Project) -> dict[str, object]:
            if opacity < 0 or opacity > 1.0:
                raise TimelineValidationError("Opacity must be in [0.0, 1.0].")
            _, _, clip = self._find_track_and_clip(proj, track_id, clip_id)
            clip.opacity = opacity
            return {"clip_id": clip_id, "opacity": opacity}

        return self._apply_transaction("set_clip_opacity", f"Set clip opacity to {opacity}", _op)

    def add_marker(self, marker: Marker) -> Project:
        def _op(proj: Project) -> dict[str, object]:
            tl = proj.get_active_timeline()
            tl.markers.append(marker)
            return {"marker_id": marker.id, "name": marker.name}

        return self._apply_transaction("add_marker", f"Added marker '{marker.name}'", _op)

    def add_transition(self, track_id: str, transition: Transition) -> Project:
        def _op(proj: Project) -> dict[str, object]:
            tl = proj.get_active_timeline()
            target_track = next((t for t in tl.tracks if t.id == track_id), None)
            if target_track is None:
                raise KeyError(f"Track '{track_id}' not found.")
            if target_track.locked:
                raise TimelineValidationError(f"Track '{target_track.name}' is locked.")
            target_track.transitions.append(transition)
            return {"transition_id": transition.id, "type": transition.transition_type}

        return self._apply_transaction("add_transition", f"Added {transition.transition_type} transition", _op)
