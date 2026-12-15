"""Generate reviewable pytest scaffolds from static Python test suggestions.

Generated tests are intentionally TODO-based: ARIA does not guess imports,
expected values, or execute user code.
"""
from __future__ import annotations

import keyword
import re
from typing import Any

from aria.test_suggestions import suggest_python_tests


def _safe_identifier(value: str) -> str:
    cleaned = re.sub(r"\\W+", "_", value).strip("_").lower() or "function"
    if cleaned[0].isdigit():
        cleaned = "item_" + cleaned
    if keyword.iskeyword(cleaned):
        cleaned += "_"
    return cleaned


def generate_pytest_scaffold(source: str) -> dict[str, Any]:
    """Return pytest test stubs inferred from source without executing it."""
    analysis = suggest_python_tests(source)
    if not analysis["valid_syntax"]:
        return {
            "valid_syntax": False,
            "syntax_error": analysis["syntax_error"],
            "generated_code": "",
            "test_count": 0,
            "execution_performed": False,
        }

    lines = [
        '"""Generated pytest scaffold. Review TODOs and fill in expected behavior."""',
        "",
        "# TODO: import the module and functions under test.",
        "",
    ]
    count = 0
    used_names: set[str] = set()
    for item in analysis["suggestions"]:
        function_name = _safe_identifier(item["function"])
        for case in item["cases"]:
            test_name = f"test_{function_name}_{case['name']}"
            if test_name in used_names:
                suffix = 2
                while f"{test_name}_{suffix}" in used_names:
                    suffix += 1
                test_name = f"{test_name}_{suffix}"
            used_names.add(test_name)
            lines.extend([
                f"def {test_name}():",
                f'    """{case["purpose"]}"""',
                "    # TODO: arrange inputs and call the function under test.",
                "    # TODO: assert the expected result or exception.",
                "    pass",
                "",
            ])
            count += 1

    return {
        "valid_syntax": True,
        "syntax_error": None,
        "generated_code": "\\n".join(lines).rstrip() + "\\n",
        "test_count": count,
        "execution_performed": False,
        "scope": "pytest scaffold only; imports, expected values, and assertions require developer review",
    }
