"""Topological VFX Graph Validator & Frame Evaluator (Cycle Detection + Typed Execution)."""

from __future__ import annotations

from collections import defaultdict, deque

import numpy as np

from rain.vfx.schemas import VFXGraph, VFXNode
from rain.vfx.visual_effects import apply_vfx_effect


def validate_vfx_graph(graph: VFXGraph) -> list[str]:
    """Validate node references, Output presence, and DAG acyclicity."""
    by_id = {n.node_id: n for n in graph.nodes}
    errors: list[str] = []
    if not any(n.node_type == "Output" for n in graph.nodes):
        errors.append("VFXGraph must contain an Output node.")

    indeg: dict[str, int] = {n.node_id: 0 for n in graph.nodes}
    adj: dict[str, list[str]] = defaultdict(list)
    for c in graph.connections:
        if c.source_node_id not in by_id or c.target_node_id not in by_id:
            errors.append(f"Invalid connection {c.source_node_id} -> {c.target_node_id}.")
            continue
        adj[c.source_node_id].append(c.target_node_id)
        indeg[c.target_node_id] += 1

    if errors:
        return errors

    q = deque([nid for nid, deg in indeg.items() if deg == 0])
    visited = 0
    while q:
        cur = q.popleft()
        visited += 1
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                q.append(nxt)
    if visited != len(graph.nodes):
        errors.append("Cycle detected in VFXGraph.")
    return errors


def topological_order(graph: VFXGraph) -> list[VFXNode]:
    errs = validate_vfx_graph(graph)
    if errs:
        raise ValueError("; ".join(errs))
    by_id = {n.node_id: n for n in graph.nodes}
    indeg: dict[str, int] = {n.node_id: 0 for n in graph.nodes}
    adj: dict[str, list[str]] = defaultdict(list)
    for c in graph.connections:
        adj[c.source_node_id].append(c.target_node_id)
        indeg[c.target_node_id] += 1
    q = deque([nid for nid, d in indeg.items() if d == 0])
    order: list[VFXNode] = []
    while q:
        nid = q.popleft()
        order.append(by_id[nid])
        for nxt in adj[nid]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                q.append(nxt)
    return order


def execute_vfx_graph(graph: VFXGraph, input_bgr: np.ndarray, *, seed: int = 42) -> np.ndarray:
    """Execute a validated VFXGraph over an input BGR image."""
    nodes = topological_order(graph)
    incoming: dict[str, list[str]] = defaultdict(list)
    for c in graph.connections:
        incoming[c.target_node_id].append(c.source_node_id)

    buf: dict[str, np.ndarray] = {}
    out_img = input_bgr
    for node in nodes:
        src_ids = incoming.get(node.node_id, [])
        cur = buf[src_ids[0]] if src_ids and src_ids[0] in buf else input_bgr.copy()
        if not node.enabled or node.node_type in {"MediaInput", "ImageInput", "Output"}:
            buf[node.node_id] = cur
            out_img = cur
            continue
        if node.node_type in {"Glow", "Blur", "Vignette", "FilmGrain", "ChromaticAberration", "Pixelate", "Distortion"}:
            buf[node.node_id] = apply_vfx_effect(
                cur, node.node_type, intensity=float(node.parameters.get("intensity", 0.5)), seed=seed
            )
        elif node.node_type in {"Merge", "Composite"} and len(src_ids) >= 2 and src_ids[1] in buf:
            alpha = float(node.parameters.get("alpha", 0.5))
            buf[node.node_id] = np.clip(cur.astype(np.float32) * (1.0 - alpha) + buf[src_ids[1]].astype(np.float32) * alpha, 0, 255).astype(np.uint8)
        else:
            buf[node.node_id] = cur
        out_img = buf[node.node_id]
    return out_img
