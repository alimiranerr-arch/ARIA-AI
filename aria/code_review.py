"""Rule-based, non-executing code review for supported ARIA languages."""
from __future__ import annotations

import ast
import re
from dataclasses import asdict, dataclass

from aria.code_intelligence import detect_language


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    line: int
    message: str


_RULES = {
    "JavaScript": [
        ("JS001", "warning", "Loose equality may cause unexpected type coercion; consider ===.", "=="),
        ("JS002", "warning", "Use of eval() executes dynamically constructed code; review carefully.", "eval("),
        ("JS003", "info", "debugger statement should usually be removed before release.", "debugger"),
    ],
    "TypeScript": [
        ("TS001", "warning", "Loose equality may cause unexpected type coercion; consider ===.", "=="),
        ("TS002", "warning", "Use of eval() executes dynamically constructed code; review carefully.", "eval("),
        ("TS003", "info", "The 'any' type weakens static type checking.", ": any"),
    ],
    "Java": [
        ("JA001", "warning", "Use of Runtime.exec should receive careful input validation.", "Runtime.getRuntime().exec"),
        ("JA002", "info", "System.out.println may be temporary debugging output.", "System.out.println"),
    ],
    "Swift": [
        ("SW001", "warning", "Force unwrapping can cause a runtime failure when the value is nil.", "!"),
        ("SW002", "info", "print() may be temporary debugging output.", "print("),
    ],
}


def _review_python(source: str) -> list[Finding]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    findings: list[Finding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "eval":
            findings.append(Finding("PY002", "warning", "Use of eval() executes dynamically constructed code; review carefully.", node.lineno))
        elif isinstance(node, ast.Compare):
            comparators = [node.left, *node.comparators]
            if isinstance(node.ops[0], (ast.Eq, ast.NotEq)) and any(
                isinstance(item, ast.Constant) and item.value is None for item in comparators
            ):
                if isinstance(node.ops[0], ast.Eq):
                    findings.append(Finding("PY001", "warning", "== None can be written more clearly as 'is None'.", node.lineno))
        elif isinstance(node, ast.ImportFrom) and any(alias.name == "*" for alias in node.names):
            findings.append(Finding("PY003", "info", "Wildcard imports make dependencies harder to inspect.", node.lineno))
    return sorted(findings, key=lambda item: (item.line, item.rule_id))


def review_code(source: str, filename: str | None = None,
                language_hint: str | None = None) -> dict:
    """Return conservative findings; this is not a compiler or security audit."""
    if not isinstance(source, str):
        raise TypeError("source must be a string")
    language = detect_language(source, filename, language_hint)
    if language is None:
        return {"language": None, "findings": [], "review_scope": "unsupported language"}
    if language == "Python":
        findings = _review_python(source)
    else:
        findings = []
        for line_number, line in enumerate(source.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("//", "/*", "*")):
                continue
            for rule_id, severity, message, token in _RULES.get(language, []):
                if token == "==":
                    matched = bool(re.search(r"(?<![=!])==(?![=])", line))
                elif token == "!":
                    matched = bool(re.search(r"(?<![=!])!(?!=)", line))
                else:
                    matched = token in line
                if matched:
                    findings.append(Finding(rule_id, severity, line_number, message))
    return {
        "language": language,
        "findings": [asdict(item) for item in findings],
        "review_scope": "AST-based Python checks and heuristic text-pattern checks for other languages; source was not executed or compiled",
    }
