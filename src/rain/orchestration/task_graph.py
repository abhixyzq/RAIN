"""Directed Acyclic Workflow Task Graph Validation & Ready-Task Scheduling."""

from __future__ import annotations

from collections import defaultdict, deque

from rain.orchestration.schemas import AgentTask, WorkflowGraph


def validate_workflow_graph(graph: WorkflowGraph) -> list[str]:
    """Validate task IDs, dependencies, and DAG acyclicity."""
    by_id = {t.task_id: t for t in graph.tasks}
    errors: list[str] = []
    indeg: dict[str, int] = {t.task_id: 0 for t in graph.tasks}
    adj: dict[str, list[str]] = defaultdict(list)

    for task in graph.tasks:
        for dep in task.dependencies:
            if dep.upstream_task_id not in by_id:
                errors.append(f"Task '{task.task_id}' depends on missing task '{dep.upstream_task_id}'.")
                continue
            adj[dep.upstream_task_id].append(task.task_id)
            indeg[task.task_id] += 1

    if errors:
        return errors

    q = deque([tid for tid, deg in indeg.items() if deg == 0])
    visited = 0
    while q:
        cur = q.popleft()
        visited += 1
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                q.append(nxt)
    if visited != len(graph.tasks):
        errors.append("Cycle detected in WorkflowGraph.")
    return errors


def get_ready_tasks(graph: WorkflowGraph, completed_ids: set[str]) -> list[AgentTask]:
    """Return all PENDING tasks whose required upstream dependencies are in `completed_ids`."""
    ready: list[AgentTask] = []
    for task in graph.tasks:
        if task.status != "PENDING":
            continue
        if all(
            (not dep.required) or (dep.upstream_task_id in completed_ids)
            for dep in task.dependencies
        ):
            ready.append(task)
    return ready
