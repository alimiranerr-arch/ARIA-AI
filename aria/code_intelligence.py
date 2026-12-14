"""Safe code-intelligence primitives for ARIA's programming curriculum.

This module performs bounded static inspection and creates review reports.
It deliberately does not execute submitted source code. Runtime execution must
be delegated to a separately isolated sandbox with resource and network limits.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Iterable


class CodeIntelligenceError(ValueError):
    """Raised for invalid source submissions or task definitions."""


@dataclass(frozen=True)
class Diagnostic:
    code: str
    severity: str
    message: str
    line: int | None = None


@dataclass(frozen=True)
class CodeAnalysis:
    language: str
    valid_syntax: bool | None
    diagnostics: tuple[Diagnostic, ...]
    metrics: dict[str, int]


@dataclass(frozen=True)
class CodeTask:
    task_id: str
    language: str
    prompt: str
    requirements: tuple[str, ...]
    acceptance_criteria: tuple[str, ...]


def create_task(data: dict) -> CodeTask:
    if not isinstance(data, dict):
        raise CodeIntelligenceError("Task must be an object")
    fields = ("task_id", "language", "prompt")
    if any(not isinstance(data.get(k), str) or not data[k].strip() for k in fields):
        raise CodeIntelligenceError("Task ID, language, and prompt are required")
    requirements = data.get("requirements")
    criteria = data.get("acceptance_criteria")
    for name, value in (("requirements", requirements), ("acceptance_criteria", criteria)):
        if not isinstance(value, list) or not value or any(
            not isinstance(item, str) or not item.strip() for item in value
        ):
            raise CodeIntelligenceError(f"{name} must be a non-empty list of text")
    return CodeTask(data["task_id"], data["language"], data["prompt"],
                    tuple(requirements), tuple(criteria))


def _python_analysis(source: str) -> CodeAnalysis:
    diagnostics: list[Diagnostic] = []
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        diagnostics.append(Diagnostic("PY_SYNTAX", "error", exc.msg, exc.lineno))
        return CodeAnalysis("Python", False, tuple(diagnostics), {"lines": len(source.splitlines())})

    for node in ast.walk(tree):
        if isinstance(node, (ast.Exec,)) if hasattr(ast, "Exec") else False:
            diagnostics.append(Diagnostic("PY_EXEC", "warning", "Dynamic execution requires security review.", getattr(node, "lineno", None)))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in {"eval", "exec", "compile"}:
                diagnostics.append(Diagnostic(
                    "PY_DYNAMIC_CODE", "warning",
                    f"Dynamic code operation '{node.func.id}' requires security review.",
                    getattr(node, "lineno", None),
                ))
            if node.func.id in {"input", "open"}:
                diagnostics.append(Diagnostic(
                    "PY_IO", "info", f"'{node.func.id}' performs external input/output; test boundaries.",
                    getattr(node, "lineno", None),
                ))
    functions = sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in ast.walk(tree))
    classes = sum(isinstance(n, ast.ClassDef) for n in ast.walk(tree))
    return CodeAnalysis("Python", True, tuple(diagnostics), {
        "lines": len(source.splitlines()), "functions": functions, "classes": classes,
    })


def _javascript_analysis(source: str) -> CodeAnalysis:
    # Lightweight lexical balance check only; this is not a JavaScript parser.
    pairs = {")": "(", "]": "[", "}": "{"}
    opening = set(pairs.values())
    stack: list[tuple[str, int]] = []
    quote: str | None = None
    escaped = False
    line = 1
    diagnostics: list[Diagnostic] = []
    for char in source:
        if char == "\n":
            line += 1
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in {"'", '"', "`"}:
            quote = char
        elif char in opening:
            stack.append((char, line))
        elif char in pairs:
            if not stack or stack[-1][0] != pairs[char]:
                diagnostics.append(Diagnostic("JS_DELIMITER", "error", f"Unexpected '{char}'.", line))
                break
            stack.pop()
    if quote:
        diagnostics.append(Diagnostic("JS_STRING", "error", "Unterminated string/template literal.", line))
    if stack:
        diagnostics.append(Diagnostic("JS_DELIMITER", "error", f"Unclosed '{stack[-1][0]}'.", stack[-1][1]))
    if "eval(" in source or "new Function(" in source:
        diagnostics.append(Diagnostic("JS_DYNAMIC_CODE", "warning", "Dynamic code execution requires security review."))
    valid = not any(d.severity == "error" for d in diagnostics)
    return CodeAnalysis("JavaScript", valid, tuple(diagnostics), {"lines": len(source.splitlines())})


def analyze_source(language: str, source: str) -> CodeAnalysis:
    """Analyze source without running it; unsupported languages return an explicit error."""
    if not isinstance(language, str) or not language.strip():
        raise CodeIntelligenceError("A language name is required")
    if not isinstance(source, str) or not source.strip():
        raise CodeIntelligenceError("Source code must be non-empty text")
    if len(source) > 200_000:
        raise CodeIntelligenceError("Source exceeds the 200 KB inspection limit")
    normalized = language.casefold().strip()
    if normalized == "python":
        return _python_analysis(source)
    if normalized in {"javascript", "js"}:
        return _javascript_analysis(source)
    raise CodeIntelligenceError(f"No static analyzer is registered for {language}")


def build_review_report(analysis: CodeAnalysis, evidence: dict[str, bool]) -> dict:
    """Return evidence-based review readiness; never invent a quality percentage."""
    categories = (
        "language_specification_coverage", "idiomatic_code_quality",
        "error_handling_and_edge_cases", "testing_and_debugging",
        "documentation_and_maintainability",
    )
    if not isinstance(evidence, dict) or any(type(evidence.get(k)) is not bool for k in categories):
        raise CodeIntelligenceError("Every review category needs an explicit boolean evidence flag")
    blockers = [d.message for d in analysis.diagnostics if d.severity == "error"]
    blockers.extend(f"Missing evidence: {name}" for name in categories if not evidence[name])
    return {
        "language": analysis.language,
        "syntax_valid": analysis.valid_syntax,
        "categories_with_evidence": sum(evidence.values()),
        "categories_total": len(categories),
        "ready_for_human_professional_review": not blockers and analysis.valid_syntax is True,
        "blockers": blockers,
        "score_percent": None,  # Only a qualified reviewer can award a score.
    }
