"""RAIN VFX Node Graph, Compositing Effects, and Blender 3D Backend Gate (Phase 09)."""

from rain.vfx.blender_backend import Scene3DSpec, get_blender_status
from rain.vfx.node_graph import execute_vfx_graph, validate_vfx_graph
from rain.vfx.schemas import VFXConnection, VFXGraph, VFXNode
from rain.vfx.visual_effects import apply_vfx_effect

__all__ = [
    "Scene3DSpec",
    "VFXConnection",
    "VFXGraph",
    "VFXNode",
    "apply_vfx_effect",
    "execute_vfx_graph",
    "get_blender_status",
    "validate_vfx_graph",
]
