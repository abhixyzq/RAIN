"""AST-Whitelisted Safe Procedural Animation Expression Evaluator (Zero eval/exec)."""

from __future__ import annotations

import ast
import math
import operator
from typing import Callable

_ALLOWED_FUNCS: dict[str, Callable[..., float]] = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "abs": abs,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "floor": math.floor,
}
_ALLOWED_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.Mod: operator.mod,
}
_ALLOWED_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval_node(node: ast.AST, env: dict[str, float]) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body, env)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in env:
        return env[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARY:
        return _ALLOWED_UNARY[type(node.op)](_eval_node(node.operand, env))
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_OPS:
        left = _eval_node(node.left, env)
        right = _eval_node(node.right, env)
        if isinstance(node.op, ast.Div) and abs(right) < 1e-9:
            return 0.0
        return _ALLOWED_OPS[type(node.op)](left, right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _ALLOWED_FUNCS and not node.keywords:
        args = [_eval_node(a, env) for a in node.args]
        return float(_ALLOWED_FUNCS[node.func.id](*args))
    raise ValueError(f"Disallowed expression construct: {ast.dump(node)}")


def evaluate_safe_expression(expr: str, *, t: float, seed: int = 42) -> float:
    """Safely evaluate a bounded mathematical expression with variables `t`, `pi`, and `seed`."""
    if len(expr) > 256:
        raise ValueError("Expression exceeds maximum length (256 chars).")
    tree = ast.parse(expr, mode="eval")
    return _eval_node(tree, {"t": float(t), "pi": math.pi, "seed": float(seed)})
