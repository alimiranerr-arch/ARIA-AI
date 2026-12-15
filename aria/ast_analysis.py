"""Non-executing Python AST inspection helpers for ARIA.

The parser builds Python's abstract syntax tree but never imports or executes
the supplied source. Syntax errors are returned as structured data.
"""
from __future__ import annotations

import ast
from typing import Any


def analyze_python_ast(source: str) -> dict[str, Any]:
    """Return structural information from Python source without executing it."""
    if not isinstance(source, str):
        raise TypeError("source must be a string")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return {
            "valid_syntax": False,
            "syntax_error": {
                "message": exc.msg,
                "line": exc.lineno,
                "column": exc.offset,
            },
            "functions": [],
            "classes": [],
            "imports": [],
            "calls": [],
        }

    functions: list[dict[str, Any]] = []
    classes: list[dict[str, Any]] = []
    imports: list[str] = []
    calls: list[dict[str, Any]] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append({
                "name": node.name,
                "line": node.lineno,
                "async": isinstance(node, ast.AsyncFunctionDef),
                "argument_count": len(node.args.posonlyargs) + len(node.args.args) + len(node.args.kwonlyargs),
            })
        elif isinstance(node, ast.ClassDef):
            classes.append({"name": node.name, "line": node.lineno})
        elif isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append("." * (node.level or 0) + (node.module or ""))
        elif isinstance(node, ast.Call):
            name = _call_name(node.func)
            if name:
                calls.append({"name": name, "line": node.lineno})

    return {
        "valid_syntax": True,
        "syntax_error": None,
        "functions": sorted(functions, key=lambda item: item["line"]),
        "classes": sorted(classes, key=lambda item: item["line"]),
        "imports": imports,
        "calls": sorted(calls, key=lambda item: item["line"]),
    }


def _call_name(node: ast.expr) -> str | None:
    parts: list[str] = []
    current: ast.expr = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if isinstance(current, ast.Name):
        parts.append(current.id)
        return ".".join(reversed(parts))
    return None
