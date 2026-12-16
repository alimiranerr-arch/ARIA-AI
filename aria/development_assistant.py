"""Unified, non-executing development inspection pipeline for ARIA."""
from __future__ import annotations

from typing import Any

from aria.ast_analysis import analyze_python_ast
from aria.code_intelligence import analyze_code
from aria.code_review import review_code
from aria.language_structure import analyze_language_structure
from aria.pytest_generator import generate_pytest_scaffold
from aria.test_suggestions import suggest_python_tests


def analyze_development_task(
    source: str,
    filename: str | None = None,
    language_hint: str | None = None,
) -> dict[str, Any]:
    """Combine code metadata, review, and Python-only test planning.

    This orchestration layer never imports, compiles, or executes submitted code.
    Python AST and pytest planning are omitted for other detected languages.
    """
    if not isinstance(source, str):
        raise TypeError("source must be a string")

    overview = analyze_code(source, filename=filename, hint=language_hint)
    review = review_code(source, filename=filename, language_hint=language_hint)
    language = overview["language"]

    result: dict[str, Any] = {
        "language": language,
        "supported": overview["supported"],
        "overview": overview,
        "review": review,
        "language_structure": analyze_language_structure(source, filename=filename, language_hint=language_hint),
        "python_ast": None,
        "test_suggestions": None,
        "pytest_scaffold": None,
        "execution_performed": False,
        "limitations": [
            "Static inspection only; source was not executed or compiled.",
            "Heuristic findings may be incomplete or produce false positives.",
            "Generated test scaffolds contain TODOs and require developer review.",
        ],
    }

    if language == "Python":
        result["python_ast"] = analyze_python_ast(source)
        result["test_suggestions"] = suggest_python_tests(source)
        result["pytest_scaffold"] = generate_pytest_scaffold(source)

    return result
