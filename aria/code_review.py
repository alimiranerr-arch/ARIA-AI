"""Rule-based, non-executing code review for supported ARIA languages."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterable

from aria.code_intelligence import detect_language


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: str
    line: int
    message: str


_RULES = {
    "Python": [
        ("PY001", "warning", "== None can be written more clearly as 'is None'.", "== None"),
        ("PY002", "warning", "Use of eval() executes dynamically constructed code; review carefully.", "eval("),
        ("PY003", "info", "Wildcard imports make dependencies harder to inspect.", "import *"),
    ],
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


def review_code(source: str, filename: str | None = None,
                language_hint: str | None = None) -> dict:
    """Return conservative text-pattern findings; this is not a compiler or security audit."""
    language = detect_language(source, filename, language_hint)
    if language is None:
        return {"language": None, "findings": [], "review_scope": "unsupported language"}
    findings: list[Finding] = []
    for line_number, line in enumerate(source.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "//", "/*", "*")):
            continue
        for rule_id, severity, message, token in _RULES.get(language, []):
            if token == "==":
                matched = "==" in line and "===" not in line and "!=" not in line and "==" not in line.replace("===", "")
            elif token == "!":
                matched = "!" in line and "!=" not in line and "!!" not in line
            else:
                matched = token in line
            if matched:
                findings.append(Finding(rule_id, severity, line_number, message))
    return {
        "language": language,
        "findings": [asdict(item) for item in findings],
        "review_scope": "heuristic text-pattern review; source was not executed or compiled",
    }
