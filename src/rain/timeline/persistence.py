"""Atomic project persistence and directory layout management."""

from __future__ import annotations

import re
from pathlib import Path

from rain.core.security import atomic_write_text, validate_local_path
from rain.timeline.models import Project, TIMELINE_SCHEMA_VERSION, Timeline, Track

_SLUG_RE = re.compile(r"[^a-zA-Z0-9_-]+")


def slugify_project_name(name: str) -> str:
    slug = _SLUG_RE.sub("-", name.strip()).strip("-").lower()
    return slug or "rain-project"


def create_project(
    name: str,
    projects_root: Path,
    *,
    width: int = 1920,
    height: int = 1080,
    fps_num: int = 30,
    fps_den: int = 1,
) -> tuple[Project, Path]:
    """Create a new RAIN project directory and save initial project.json atomically."""
    slug = slugify_project_name(name)
    project_dir = validate_local_path(projects_root.resolve() / slug, approved_roots=[projects_root])
    project_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("proxies", "thumbnails", "renders"):
        (project_dir / sub).mkdir(exist_ok=True)

    timeline = Timeline(
        name="Main Timeline",
        frame_rate_num=fps_num,
        frame_rate_den=fps_den,
        width=width,
        height=height,
        tracks=[
            Track(name="V1", kind="video", order=0),
            Track(name="A1", kind="audio", order=1),
        ],
    )
    project = Project(
        name=name,
        timelines=[timeline],
        active_timeline_id=timeline.id,
    )
    project.output_settings.width = width
    project.output_settings.height = height
    project.output_settings.frame_rate_num = fps_num
    project.output_settings.frame_rate_den = fps_den

    project_file = project_dir / "project.json"
    save_project(project, project_file)
    return project, project_file


def save_project(project: Project, project_file: Path) -> Path:
    """Atomically save a RAIN Project to disk."""
    content = project.model_dump_json(indent=2)
    return atomic_write_text(project_file.resolve(), content)


def load_project(project_file: Path | str, approved_roots: list[Path] | None = None) -> Project:
    """Load and validate a RAIN Project JSON file."""
    resolved = validate_local_path(project_file, approved_roots=approved_roots, must_exist=True)
    if resolved.is_dir():
        resolved = resolved / "project.json"
    raw = resolved.read_text(encoding="utf-8")
    project = Project.model_validate_json(raw)
    if project.schema_version != TIMELINE_SCHEMA_VERSION:
        raise ValueError(
            f"Unsupported project schema_version '{project.schema_version}' (expected '{TIMELINE_SCHEMA_VERSION}')."
        )
    return project
