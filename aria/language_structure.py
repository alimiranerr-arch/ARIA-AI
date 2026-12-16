"""Conservative declaration extraction for ARIA's non-Python code tools.

This is a lightweight source reader, not a compiler or full parser. It reports
only recognizable declarations and labels its results as heuristic.
"""
from __future__ import annotations

import re

from aria.code_intelligence import detect_language


_PATTERNS = {
    "JavaScript": {
        "functions": re.compile(
            r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\(|"
            r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*"
            r"(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>"
        ),
        "types": re.compile(r"\bclass\s+([A-Za-z_$][\w$]*)\b"),
        "variables": re.compile(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\b"),
        "imports": re.compile(r"^\s*import\s+.+?\s+from\s+['\"]([^'\"]+)['\"]", re.M),
        "control": re.compile(r"\b(if|else|for|while|switch|case|try|catch)\b"),
    },
    "TypeScript": {
        "functions": re.compile(
            r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\(|"
            r"\b(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=\s*"
            r"(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>"
        ),
        "types": re.compile(
            r"\b(?:class|interface|type|enum)\s+([A-Za-z_$][\w$]*)\b"
        ),
        "variables": re.compile(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\b"),
        "imports": re.compile(r"^\s*import\s+.+?\s+from\s+['\"]([^'\"]+)['\"]", re.M),
        "control": re.compile(r"\b(if|else|for|while|switch|case|try|catch)\b"),
    },
    "Java": {
        "functions": re.compile(
            r"\b(?:public|protected|private)\s+"
            r"(?:(?:static|final|abstract|synchronized)\s+)*"
            r"[\w$<>\[\].?,]+\s+([A-Za-z_$][\w$]*)\s*\([^;{}]*\)\s*\{"
        ),
        "types": re.compile(r"\b(?:class|interface|enum|record)\s+([A-Za-z_$][\w$]*)\b"),
        "variables": re.compile(
            r"\b(?:String|int|long|double|float|boolean|var|[A-Z][\w<>]*)\s+"
            r"([A-Za-z_$][\w$]*)\s*(?=[=;,])"
        ),
        "imports": re.compile(r"^\s*import\s+(?:static\s+)?([\w.*]+)\s*;", re.M),
        "control": re.compile(r"\b(if|else|for|while|switch|case|try|catch)\b"),
    },
    "Swift": {
        "functions": re.compile(r"\bfunc\s+([A-Za-z_][\w]*)\s*\("),
        "types": re.compile(r"\b(?:class|struct|enum|protocol|actor)\s+([A-Za-z_][\w]*)\b"),
        "variables": re.compile(r"\b(?:let|var)\s+([A-Za-z_][\w]*)\b"),
        "imports": re.compile(r"^\s*import\s+([A-Za-z_][\w.]*)", re.M),
        "control": re.compile(r"\b(if|else|for|while|switch|case|do|catch|guard)\b"),
    },
}


def _strip_comments(source: str, language: str) -> str:
    """Remove ordinary comments while preserving line breaks and string literals.

    This intentionally handles common single-line comments only; block-comment
    and string edge cases remain a documented limitation of this heuristic.
    """
    marker = "#" if language == "Python" else "//"
    output = []
    for line in source.splitlines():
        if language == "Python":
            # Keep this module focused on the four non-Python heuristic readers.
            output.append(line)
            continue
        index = line.find(marker)
        output.append(line if index < 0 else line[:index])
    return "\n".join(output)


def analyze_language_structure(
    source: str,
    filename: str | None = None,
    language_hint: str | None = None,
) -> dict:
    """Extract recognizable declarations without compiling or executing source."""
    if not isinstance(source, str):
        raise TypeError("source must be a string")
    language = detect_language(source, filename, language_hint)
    if language not in _PATTERNS:
        return {
            "language": language,
            "supported": False,
            "functions": [],
            "types": [],
            "variables": [],
            "imports": [],
            "control_flow_keyword_count": 0,
            "analysis_kind": "unsupported",
            "execution_performed": False,
        }

    text = _strip_comments(source, language)
    patterns = _PATTERNS[language]

    def names(pattern: re.Pattern[str], groups: bool = False) -> list[str]:
        found = []
        for match in pattern.finditer(text):
            value = next((item for item in match.groups() if item), match.group(0))
            if value not in found:
                found.append(value)
        return found

    return {
        "language": language,
        "supported": True,
        "functions": names(patterns["functions"]),
        "types": names(patterns["types"]),
        "variables": names(patterns["variables"]),
        "imports": names(patterns["imports"]),
        "control_flow_keyword_count": len(patterns["control"].findall(text)),
        "analysis_kind": "heuristic declaration extraction; not a compiler or full AST",
        "execution_performed": False,
    }
