"""Read-only Python source inspection for Agent Mode.

This module parses source into an AST. It never imports, compiles to bytecode,
or executes user-provided code. Findings are advisory, not a security sandbox.
"""
from __future__ import annotations

import ast
from typing import Any, Mapping

from aria.agent_kernel import PermissionTier, ToolRegistry, ToolSpec

MAX_SOURCE_BYTES = 64 * 1024
MAX_REPORTED_ITEMS = 200

_SENSITIVE_CALLS = {
    "eval", "exec", "compile", "__import__", "breakpoint",
}
_SENSITIVE_MODULES = {
    "subprocess", "socket", "ctypes", "multiprocessing",
}


class PythonInspectionError(ValueError):
    """Raised when source is too large or cannot be inspected safely."""


class PythonCodeInspector:
    """Provide bounded, non-executing structural inspection of Python source."""

    def inspect(self, source: str) -> dict[str, Any]:
        if not isinstance(source, str):
            raise TypeError("source must be a string")
        try:
            source_size = len(source.encode("utf-8"))
        except UnicodeEncodeError as exc:
            raise PythonInspectionError("Python source must be valid UTF-8 text") from exc
        if source_size > MAX_SOURCE_BYTES:
            raise PythonInspectionError("Python source exceeds the 64 KiB inspection limit")

        try:
            tree = ast.parse(source, filename="<agent-input>", mode="exec")
        except SyntaxError as exc:
            return {
                "language": "python",
                "syntax_valid": False,
                "syntax_error": {
                    "message": exc.msg,
                    "line": exc.lineno,
                    "column": exc.offset,
                },
                "imports": [],
                "definitions": [],
                "warnings": [],
                "execution_performed": False,
            }
        except (ValueError, TypeError, MemoryError, RecursionError) as exc:
            raise PythonInspectionError("Python source could not be parsed safely") from exc

        imports: set[str] = set()
        definitions: list[dict[str, Any]] = []
        warnings: list[dict[str, Any]] = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.add(alias.name)
                    root = alias.name.split(".", 1)[0]
                    if root in _SENSITIVE_MODULES:
                        warnings.append({
                            "kind": "sensitive_import",
                            "name": alias.name,
                            "line": node.lineno,
                        })
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if module:
                    imports.add(module)
                    if module.split(".", 1)[0] in _SENSITIVE_MODULES:
                        warnings.append({
                            "kind": "sensitive_import",
                            "name": module,
                            "line": node.lineno,
                        })
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                definitions.append({
                    "kind": "class" if isinstance(node, ast.ClassDef) else "function",
                    "name": node.name,
                    "line": node.lineno,
                })
            elif isinstance(node, ast.Call):
                called_name = self._call_name(node.func)
                sensitive_prefix = called_name.split(".", 1)[0]
                if called_name in _SENSITIVE_CALLS or sensitive_prefix in {"os", "subprocess", "ctypes", "socket"}:
                    warnings.append({
                        "kind": "dynamic_code_operation",
                        "name": called_name,
                        "line": node.lineno,
                    })

        return {
            "language": "python",
            "syntax_valid": True,
            "syntax_error": None,
            "imports": sorted(imports)[:MAX_REPORTED_ITEMS],
            "definitions": definitions[:MAX_REPORTED_ITEMS],
            "warnings": warnings[:MAX_REPORTED_ITEMS],
            "execution_performed": False,
            "analysis_scope": "syntax_and_ast_only",
        }

    @staticmethod
    def _call_name(node: ast.expr) -> str:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            parent = PythonCodeInspector._call_name(node.value)
            return f"{parent}.{node.attr}" if parent else node.attr
        return ""

    def register(self, registry: ToolRegistry) -> None:
        registry.register(ToolSpec(
            "code.inspect_python",
            lambda arguments: self.inspect(arguments["source"]),
            PermissionTier.READ_ONLY,
            "Parse Python source without executing it and report structure and advisory warnings.",
            argument_types={"source": str},
            required_arguments=("source",),
        ))
