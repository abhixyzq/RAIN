"""Prompt-Based Targeted Project Revision Engine (preserves locked tracks & undo/redo)."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from rain.timeline.models import RationalTime
from rain.timeline.operations import TimelineEditor, TimelineValidationError

_DURATION_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:sec|second|seconds|s\b)", re.IGNORECASE)


class RevisionResult(BaseModel):
    """Structured summary of a targeted prompt-based timeline revision."""

    revision_prompt: str
    old_version: int
    new_version: int
    old_duration_seconds: float
    new_duration_seconds: float
    applied_changes: list[str] = Field(default_factory=list)


def _ripple_track(editor: TimelineEditor, track_id: str) -> None:
    tl = editor.project.get_active_timeline()
    track = next(t for t in tl.tracks if t.id == track_id)
    ordered_ids = [c.id for c in sorted(track.clips, key=lambda c: c.timeline_start.to_seconds())]
    editor.reorder_clips(track_id, ordered_ids)


def apply_prompt_revision(editor: TimelineEditor, revision_prompt: str) -> RevisionResult:
    """Translate a natural-language revision instruction into targeted TimelineEditor mutations."""
    low = revision_prompt.lower()
    tl = editor.project.get_active_timeline()
    old_ver = editor.project.project_version
    old_dur = round(tl.duration.to_seconds(), 3)
    changes: list[str] = []

    v_track = next((t for t in tl.tracks if t.kind == "video"), None)
    if v_track is None or not v_track.clips:
        raise ValueError("Active timeline has no video clips to revise.")
    if v_track.locked:
        raise TimelineValidationError(f"Primary video track '{v_track.name}' is locked.")

    sorted_clips = sorted(v_track.clips, key=lambda c: c.timeline_start.to_seconds())

    # 1. Remove specific clip (e.g. "remove the second clip", "remove last clip", "remove first clip")
    if "remove" in low or "delete" in low:
        target_idx = 0
        if "second" in low or "2nd" in low:
            target_idx = 1
        elif "third" in low or "3rd" in low:
            target_idx = 2
        elif "last" in low:
            target_idx = len(sorted_clips) - 1
        if target_idx >= len(sorted_clips):
            raise IndexError(f"Cannot remove clip #{target_idx + 1}; track only has {len(sorted_clips)} clips.")
        target_clip = sorted_clips[target_idx]
        editor.remove_clip(v_track.id, target_clip.id)
        if target_idx < len(sorted_clips) - 1:
            _ripple_track(editor, v_track.id)
        changes.append(f"Removed clip '{target_clip.name}'.")

    # 2. Make introduction / first clip faster
    elif ("intro" in low or "introduction" in low or "first" in low) and ("faster" in low or "speed" in low or "shorter" in low):
        first = sorted_clips[0]
        new_speed = min(4.0, round(first.speed * 1.5, 2))
        editor.set_clip_speed(v_track.id, first.id, new_speed)
        _ripple_track(editor, v_track.id)
        changes.append(f"Increased speed of opening clip '{first.name}' to {new_speed}x and rippled timeline.")

    # 3. Make last scene longer (or slower if at full source duration)
    elif "last" in low and ("longer" in low or "extend" in low or "slower" in low):
        last = sorted_clips[-1]
        new_speed = max(0.5, round(last.speed * 0.75, 2))
        editor.set_clip_speed(v_track.id, last.id, new_speed)
        _ripple_track(editor, v_track.id)
        changes.append(f"Adjusted last clip '{last.name}' speed to {new_speed}x to extend duration.")

    # 4. Reduce total video duration to target seconds
    elif "reduce" in low and _DURATION_RE.search(low):
        target_sec = float(_DURATION_RE.search(low).group(1))
        if target_sec <= 0:
            raise ValueError("Target duration must be positive.")
        current_sec = tl.duration.to_seconds()
        if current_sec > target_sec and sorted_clips:
            ratio = target_sec / current_sec
            for c in sorted_clips:
                new_dur = max(0.2, c.source_duration.to_seconds() * ratio)
                new_out = RationalTime.from_seconds(
                    c.source_in.to_seconds() + new_dur, c.source_in.rate_num, c.source_in.rate_den
                )
                editor.trim_clip(v_track.id, c.id, new_source_out=new_out)
            _ripple_track(editor, v_track.id)
            changes.append(f"Trimmed clips proportionally to target ~{target_sec}s.")

    # 5. Swap opening shot with second shot
    elif ("change" in low or "swap" in low) and ("opening" in low or "first" in low) and len(sorted_clips) >= 2:
        ordered = [sorted_clips[1].id, sorted_clips[0].id, *[c.id for c in sorted_clips[2:]]]
        editor.reorder_clips(v_track.id, ordered)
        changes.append(f"Swapped opening shot to '{sorted_clips[1].name}'.")

    # 6. Phase 06 Prompt-Based Effect, Color, Transition, Format, Audio, & Title Revisions
    elif "contrast" in low or "shadows" in low or "warmer" in low or "color grade" in low:
        from rain.edit.color_grading import prompt_to_color_grade
        from rain.timeline.models import Effect

        def _color_op(proj):
            t = next(tr for tr in proj.get_active_timeline().tracks if tr.id == v_track.id)
            targets = [t.clips[0]] if ("selected" in low or "first" in low) else t.clips
            for c in targets:
                if "contrast" in low:
                    c.effects.append(Effect(effect_type="color_correction", parameters={"contrast": 1.15}, order=len(c.effects)))
                elif "shadows" in low and "cool" in low:
                    c.effects.append(Effect(effect_type="color_grade", parameters={"shadows_warmth": -0.35, "highlights_warmth": 0.15}, order=len(c.effects)))
                else:
                    gp = prompt_to_color_grade(revision_prompt)
                    c.effects.append(Effect(effect_type="color_grade", parameters=gp.model_dump(), order=len(c.effects)))
            return {"count": len(targets)}

        editor._apply_transaction("revise_color", f"Applied color revision: {revision_prompt}", _color_op)
        changes.append(f"Applied color/grading revision: '{revision_prompt}'.")

    elif "zoom" in low:
        from rain.timeline.models import Effect

        def _zoom_op(proj):
            t = next(tr for tr in proj.get_active_timeline().tracks if tr.id == v_track.id)
            target = t.clips[0]
            target.effects.append(Effect(effect_type="keyframed_zoom", parameters={"start_scale": 1.0, "end_scale": 1.15}, order=len(target.effects)))
            return {"clip_id": target.id}

        editor._apply_transaction("revise_zoom", "Added slow zoom to first clip", _zoom_op)
        changes.append("Added keyframed slow zoom (1.0x -> 1.15x) to first clip.")

    elif "remove all transitions" in low:
        def _rm_tr(proj):
            t = next(tr for tr in proj.get_active_timeline().tracks if tr.id == v_track.id)
            cnt = len(t.transitions)
            t.transitions.clear()
            return {"removed": cnt}

        editor._apply_transaction("remove_transitions", "Removed all transitions while preserving cuts", _rm_tr)
        changes.append("Removed all transitions while preserving cuts.")

    elif "cross dissolve" in low or "transition" in low:
        from rain.timeline.models import Transition

        def _rep_tr(proj):
            t = next(tr for tr in proj.get_active_timeline().tracks if tr.id == v_track.id)
            if len(t.clips) < 2:
                raise ValueError("Need at least 2 clips for a transition.")
            sc = sorted(t.clips, key=lambda c: c.timeline_start.to_seconds())
            tr_dur = RationalTime.from_seconds(0.5, tl.frame_rate_num, tl.frame_rate_den)
            t.transitions = [Transition(transition_type="crossfade", duration=tr_dur, outgoing_clip_id=sc[0].id, incoming_clip_id=sc[1].id)]
            return {"type": "crossfade"}

        editor._apply_transaction("revise_transition", "Set transition to cross dissolve", _rep_tr)
        changes.append("Set transition between opening clips to cross dissolve (0.5s).")

    elif "vertical" in low:
        def _vert(proj):
            active = proj.get_active_timeline()
            active.width, active.height = 1080, 1920
            proj.output_settings.width, proj.output_settings.height = 1080, 1920
            return {"resolution": "1080x1920"}

        editor._apply_transaction("reframe_vertical", "Changed project to vertical 9:16 (1080x1920)", _vert)
        changes.append("Changed project & timeline resolution to vertical 9:16 (1080x1920).")

    elif "fade out" in low and ("music" in low or "audio" in low):
        from rain.timeline.models import Effect

        def _fade_aud(proj):
            a_tracks = [t for t in proj.get_active_timeline().tracks if t.kind == "audio" and not t.locked]
            for at in a_tracks:
                for ac in at.clips:
                    ac.effects.append(Effect(effect_type="fade_out", parameters={"duration": 1.0}, order=len(ac.effects)))
            return {"audio_tracks": len(a_tracks)}

        editor._apply_transaction("fade_out_audio", "Added 1.0s fade-out to background audio", _fade_aud)
        changes.append("Added 1.0s fade-out to unlocked background audio clips.")

    elif "title" in low:
        from rain.timeline.models import Effect

        def _add_title(proj):
            t = next(tr for tr in proj.get_active_timeline().tracks if tr.id == v_track.id)
            c0 = t.clips[0]
            c0.effects.append(Effect(effect_type="text_overlay", parameters={"text": "RAIN Studio", "position": "top_left", "font_size": 48}, order=len(c0.effects)))
            return {"clip_id": c0.id}

        editor._apply_transaction("add_title", "Added title overlay to opening clip", _add_title)
        changes.append("Added title overlay at the beginning.")

    else:
        raise ValueError(
            f"Could not map revision instruction '{revision_prompt}' to a deterministic timeline operation."
        )

    new_tl = editor.project.get_active_timeline()
    # Keep unlocked background audio tracks aligned if video duration shrank
    v_end = max((c.timeline_end.to_seconds() for c in new_tl.tracks[0].clips), default=0.0)
    for t in new_tl.tracks:
        if t.kind == "audio" and not t.locked:
            for ac in list(t.clips):
                if ac.timeline_end.to_seconds() > v_end + 0.05 and v_end > ac.timeline_start.to_seconds() + 0.1:
                    new_aud_dur = v_end - ac.timeline_start.to_seconds()
                    new_out = RationalTime.from_seconds(
                        ac.source_in.to_seconds() + (new_aud_dur * ac.speed),
                        ac.source_in.rate_num,
                        ac.source_in.rate_den,
                    )
                    editor.trim_clip(t.id, ac.id, new_source_out=new_out)

    new_tl = editor.project.get_active_timeline()
    return RevisionResult(
        revision_prompt=revision_prompt,
        old_version=old_ver,
        new_version=editor.project.project_version,
        old_duration_seconds=old_dur,
        new_duration_seconds=round(new_tl.duration.to_seconds(), 3),
        applied_changes=changes,
    )
