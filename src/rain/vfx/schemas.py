"""Typed Schemas for RAIN Node-Based VFX Graph (Phase 09)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field


class VFXNode(BaseModel):
    """Typed node inside a RAIN VFXGraph (never executes arbitrary code)."""

    node_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    node_type: Literal[
        "MediaInput",
        "ImageInput",
        "Transform",
        "ColorCorrection",
        "Blur",
        "Mask",
        "Composite",
        "Merge",
        "Glow",
        "Distortion",
        "Displacement",
        "Vignette",
        "FilmGrain",
        "ChromaticAberration",
        "Pixelate",
        "Text",
        "Shape",
        "Output",
    ]
    label: str = ""
    parameters: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True


class VFXConnection(BaseModel):
    """Directed edge from source node to target node."""

    source_node_id: str
    target_node_id: str
    target_port: str = "input"


class VFXGraph(BaseModel):
    """Serializable, validated DAG for compositing & VFX."""

    graph_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:10])
    name: str
    nodes: list[VFXNode] = Field(default_factory=list)
    connections: list[VFXConnection] = Field(default_factory=list)
