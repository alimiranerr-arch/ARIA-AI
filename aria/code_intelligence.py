"""Lightweight, non-executing source-code inspection for ARIA.

This module identifies common programming languages and extracts simple
structural signals. It never executes submitted source code.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePath
from typing import Optional


@dataclass(frozen=True)
class LanguageSpec:
    name: str
    extensions: tuple[str, ...]
    aliases: tuple[str, ...]


LANGUAGES = (
    LanguageSpec("Python", (".py", ".pyi"), ("py",)),
    LanguageSpec("JavaScript", (".js", ".mjs", ".cjs", ".jsx"), ("javascript", "js", "node")),
    LanguageSpec("TypeScript", (".ts", ".tsx",), ("typescript", "ts")),
    LanguageSpec("Java", (".java",), ("java",)),
    LanguageSpec("Swift", (".swift",), ("swift",)),
)

_BY_ALIAS = {alias: spec for spec in LANGUAGES for alias in (spec.name.lower(), *spec.aliases)}
_BY_EXTENSION = {ext: spec for spec in LANGUAGES for ext in spec.extensions}


def supported_languages() -> list[str]:
    """Return the names currently supported by the lightweight inspector."""
    return [spec.name for spec in LANGUAGES]


def detect_language(source: str, filename: Optional[str] = None,
                    hint: Optional[str] = None) -> Optional[str]:
    """Detect a language from an explicit hint, filename, or conservative heuristics."""
    if hint:
        spec = _BY_ALIAS.get(hint.strip().lower())
        if spec:
            return spec.name
    if filename:
        spec = _BY_EXTENSION.get(PurePath(filename).suffix.lower())
        if spec:
            return spec.name

    text = source[:12000]
    if re.search(r"^\\s*(from\\s+\\w+\\s+import|import\\s+\\w+|def\\s+\\w+\\s*\\()", text, re.M):
        return "Python"
    if re.search(r"\\b(interface|type)\\s+\\w+|:\\s*(string|number|boolean)\\b", text):
        return "TypeScript"
    if re.search(r"\\b(public\\s+)?class\\s+\\w+\\s*\\{|\\bSystem\\.out\\.println", text):
        return "Java"
    if re.search(r"\\b(func|guard|let|var)\\s+\\w+|\\bimport\\s+SwiftUI", text):
        return "Swift"
    if re.search(r"\\b(const|let|function)\\s+\\w+|console\\.log\\s*\\(", text):
        return "JavaScript"
    return None


def analyze_code(source: str, filename: Optional[str] = None,
                 hint: Optional[str] = None) -> dict:
    """Return deterministic structural metadata without running the code."""
    language = detect_language(source, filename, hint)
    lines = source.splitlines()
    non_empty = [line for line in lines if line.strip()]
    result = {
        "language": language,
        "supported": language is not None,
        "line_count": len(lines),
        "non_empty_line_count": len(non_empty),
        "comment_line_count": 0,
        "function_count": 0,
        "class_count": 0,
        "imports": [],
        "execution_performed": False,
    }
    if not language:
        return result

    patterns = {
        "Python": (r"^\\s*(?:async\\s+)?def\\s+\\w+", r"^\\s*class\\s+\\w+", r"^\\s*(?:from\\s+\\S+\\s+import|import\\s+\\S+)"),
        "JavaScript": (r"\\bfunction\\s+\\w+|\\b(?:const|let|var)\\s+\\w+\\s*=\\s*(?:async\\s*)?\\([^)]*\\)\\s*=>", r"\\bclass\\s+\\w+", r"^\\s*import\\b"),
        "TypeScript": (r"\\bfunction\\s+\\w+|\\b(?:const|let)\\s+\\w+\\s*=\\s*(?:async\\s*)?\\([^)]*\\)\\s*=>", r"\\bclass\\s+\\w+|\\binterface\\s+\\w+", r"^\\s*import\\b"),
        "Java": (r"\\b(?:public|private|protected)?\\s*(?:static\\s+)?[\\w<>\\[\\]]+\\s+\\w+\\s*\\([^;]*\\)\\s*\\{", r"\\bclass\\s+\\w+", r"^\\s*import\\s+"),
        "Swift": (r"^\\s*(?:public\\s+|private\\s+)?func\\s+\\w+", r"^\\s*(?:class|struct|enum)\\s+\\w+", r"^\\s*import\\s+"),
    }
    function_re, class_re, import_re = patterns[language]
    result["function_count"] = sum(bool(re.search(function_re, line)) for line in lines)
    result["class_count"] = sum(bool(re.search(class_re, line)) for line in lines)
    result["imports"] = [line.strip() for line in lines if re.search(import_re, line)][:50]

    comment_markers = {
        "Python": lambda line: line.lstrip().startswith("#"),
        "JavaScript": lambda line: line.lstrip().startswith("//") or line.lstrip().startswith("/*") or line.lstrip().startswith("*"),
        "TypeScript": lambda line: line.lstrip().startswith("//") or line.lstrip().startswith("/*") or line.lstrip().startswith("*"),
        "Java": lambda line: line.lstrip().startswith("//") or line.lstrip().startswith("/*") or line.lstrip().startswith("*"),
        "Swift": lambda line: line.lstrip().startswith("//") or line.lstrip().startswith("/*") or line.lstrip().startswith("*"),
    }
    result["comment_line_count"] = sum(comment_markers[language](line) for line in lines)
    return result
