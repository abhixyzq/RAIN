"""Optional ComfyUI Workflow Adapter with Untrusted-Node Rejection."""

from __future__ import annotations

import socket
from typing import Any

_DISALLOWED_NODE_TYPES = {"PythonExec", "EvalNode", "ShellCommand", "CustomScript"}


def get_comfyui_status(host: str = "127.0.0.1", port: int = 8188) -> dict[str, object]:
    s = socket.socket()
    s.settimeout(0.25)
    up = s.connect_ex((host, port)) == 0
    s.close()
    return {
        "endpoint": f"http://{host}:{port}",
        "reachable": up,
        "status": "VERIFIED" if up else "BLOCKED",
        "reason": "ComfyUI API reachable." if up else "ComfyUI server is not installed/running on localhost:8188.",
    }


def validate_comfyui_workflow(workflow: dict[str, Any]) -> list[str]:
    """Reject untrusted custom execution nodes in external ComfyUI JSON workflows."""
    errors: list[str] = []
    for node_id, node in workflow.items():
        if not isinstance(node, dict):
            errors.append(f"Node '{node_id}' must be a JSON object.")
            continue
        ctype = str(node.get("class_type", ""))
        if ctype in _DISALLOWED_NODE_TYPES or "script" in ctype.lower() or "exec" in ctype.lower():
            errors.append(f"Disallowed untrusted ComfyUI node class_type '{ctype}' on node '{node_id}'.")
    return errors
