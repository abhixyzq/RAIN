"""Unit tests for canonical timeline, rational time, operations, undo/redo, persistence, and OTIO."""

from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import pytest

from rain.render.base import UnsupportedRenderOperationError
from rain.render.ffmpeg_backend import FfmpegRenderBackend
from rain.timeline.models import (
    Clip,
    Effect,
    Marker,
    Project,
    RationalTime,
    Timeline,
    Track,
    Transition,
)
from rain.timeline.operations import TimelineEditor, TimelineValidationError, validate_timeline
from rain.timeline.otio_adapter import export_otio_file, import_otio_file, otio_to_timeline, timeline_to_otio
from rain.timeline.persistence import create_project, load_project, save_project


def test_rational_time_and_fractional_framerates() -> None:
    # 23.976 fps = 24000/1001
    t1 = RationalTime.from_fps_preset(24000, "23.976")
    assert t1.rate == Fraction(24000, 1001)
    assert abs(t1.to_seconds() - 1001.0) < 1e-9

    # 29.97 fps = 30000/1001
    t2 = RationalTime.from_fps_preset(30, "29.97")
    t3 = RationalTime.from_fps_preset(60, "29.97")
    assert (t2 + t2).value == t3.value
    assert (t3 - t2).value == t2.value


def test_timeline_serialization_roundtrip() -> None:
    clip = Clip(
        name="Shot 1",
        source_path="media/shot1.mp4",
        source_in=RationalTime(value=0, rate_num=30),
        source_out=RationalTime(value=90, rate_num=30),
        timeline_start=RationalTime(value=0, rate_num=30),
    )
    tl = Timeline(
        name="Edit 1",
        tracks=[Track(name="V1", kind="video", clips=[clip])],
    )
    raw = tl.model_dump_json()
    restored = Timeline.model_validate_json(raw)
    assert restored.name == "Edit 1"
    assert restored.duration.to_seconds() == pytest.approx(3.0)
    assert restored.tracks[0].clips[0].name == "Shot 1"


def test_transactional_operations_undo_redo_and_rejection(tmp_path: Path) -> None:
    proj, proj_file = create_project("Unit Test Proj", tmp_path)
    editor = TimelineEditor(proj)
    tl = editor.project.get_active_timeline()
    v1 = tl.tracks[0]

    c1 = Clip(
        name="Clip A",
        source_path="a.mp4",
        source_in=RationalTime(value=0, rate_num=30),
        source_out=RationalTime(value=120, rate_num=30),
        timeline_start=RationalTime(value=0, rate_num=30),
    )
    editor.add_clip(v1.id, c1)
    assert len(editor.project.get_active_timeline().tracks[0].clips) == 1

    # Split at 2.0s (frame 60)
    left, right = editor.split_clip(v1.id, c1.id, RationalTime(value=60, rate_num=30))
    assert left.timeline_duration.to_seconds() == pytest.approx(2.0)
    assert right.timeline_duration.to_seconds() == pytest.approx(2.0)

    # Trim right clip
    editor.trim_clip(v1.id, right.id, new_source_out=RationalTime(value=90, rate_num=30))
    assert editor.project.get_active_timeline().tracks[0].clips[1].timeline_duration.to_seconds() == pytest.approx(1.0)

    # Invalid overlapping move must raise and leave state intact
    with pytest.raises(TimelineValidationError, match="Invalid overlap"):
        editor.move_clip(v1.id, right.id, RationalTime(value=10, rate_num=30))
    assert editor.project.get_active_timeline().tracks[0].clips[1].timeline_start.value == 60

    # Speed, volume, opacity, marker
    editor.set_clip_speed(v1.id, left.id, 2.0)
    editor.set_clip_volume(v1.id, left.id, 0.5)
    editor.set_clip_opacity(v1.id, left.id, 0.8)
    editor.add_marker(Marker(name="Beat 1", time=RationalTime(value=30, rate_num=30)))

    # Undo & redo
    prev_ver = editor.project.project_version
    editor.undo()
    assert editor.project.project_version == prev_ver - 1
    assert len(editor.project.get_active_timeline().markers) == 0
    editor.redo()
    assert editor.project.project_version == prev_ver
    assert len(editor.project.get_active_timeline().markers) == 1

    # Persistence save/load
    save_project(editor.project, proj_file)
    reloaded = load_project(proj_file)
    assert reloaded.name == "Unit Test Proj"
    assert len(reloaded.operation_history) >= 5


def test_otio_roundtrip_and_unsupported_effect_rejection(tmp_path: Path) -> None:
    c1 = Clip(
        name="Shot A",
        source_path=str(tmp_path / "a.mp4"),
        source_in=RationalTime(value=0, rate_num=30),
        source_out=RationalTime(value=60, rate_num=30),
        timeline_start=RationalTime(value=0, rate_num=30),
        effects=[Effect(effect_type="chroma_key", parameters={"color": "green"})],
    )
    tl = Timeline(
        name="OTIO Test",
        tracks=[Track(name="V1", kind="video", clips=[c1])],
        markers=[Marker(name="Start", time=RationalTime(value=15, rate_num=30))],
    )

    otio_tl, report = timeline_to_otio(tl)
    assert report.tracks_converted == 1
    assert report.clips_converted == 1
    assert report.markers_converted == 1
    assert len(report.warnings) >= 1  # warns about custom effect

    otio_path = tmp_path / "test.otio"
    export_otio_file(tl, otio_path)
    imported = import_otio_file(otio_path)
    assert imported.tracks[0].clips[0].name == "Shot A"
    assert imported.tracks[0].clips[0].timeline_duration.to_seconds() == pytest.approx(2.0)

    # Unsupported effect must be explicitly rejected by renderer
    proj = Project(name="Bad Effect", timelines=[tl], active_timeline_id=tl.id)
    backend = FfmpegRenderBackend()
    with pytest.raises(UnsupportedRenderOperationError, match="chroma_key"):
        backend.render(proj, tmp_path / "out.mp4")


def test_transition_validation_rejects_gap() -> None:
    c1 = Clip(
        id="c1",
        name="C1",
        source_path="a.mp4",
        source_in=RationalTime(value=0, rate_num=30),
        source_out=RationalTime(value=30, rate_num=30),
        timeline_start=RationalTime(value=0, rate_num=30),
    )
    c2 = Clip(
        id="c2",
        name="C2",
        source_path="b.mp4",
        source_in=RationalTime(value=0, rate_num=30),
        source_out=RationalTime(value=30, rate_num=30),
        timeline_start=RationalTime(value=60, rate_num=30),
    )
    tr = Transition(
        duration=RationalTime(value=15, rate_num=30),
        outgoing_clip_id="c1",
        incoming_clip_id="c2",
    )
    tl = Timeline(tracks=[Track(name="V1", kind="video", clips=[c1, c2], transitions=[tr])])
    errs = validate_timeline(tl)
    assert any("gap" in e for e in errs)
