"""Analyze pytest output and suggest reviewable next steps without execution."""
from __future__ import annotations

import re
from typing import Any


_SUMMARY = re.compile(r"=+\s*(.*?)\s+in\s+[0-9.]+s\s*=+")
_FAILED = re.compile(r"^FAILED\s+(.+?)(?:\s+-\s+(.+))?$", re.MULTILINE)
_ERROR = re.compile(r"^ERROR\s+(.+?)(?:\s+-\s+(.+))?$", re.MULTILINE)


def _guidance(message: str) -> list[str]:
    text = message.lower()
    if "assertionerror" in text or "assert " in text:
        return [
            "Compare the actual value with the test's expected value.",
            "Check whether the test expectation or implementation matches the documented behavior.",
        ]
    if "modulenotfounderror" in text or "importerror" in text:
        return [
            "Verify the module name, package layout, and import path.",
            "Check that required dependencies are declared and installed in the test environment.",
        ]
    if "typeerror" in text:
        return [
            "Check argument types, function signatures, and missing or unexpected arguments.",
            "Add or update input validation where the API contract requires it.",
        ]
    if "syntaxerror" in text or "indentationerror" in text:
        return [
            "Inspect the reported file and line for invalid syntax or indentation.",
            "Run a syntax check after correcting the source.",
        ]
    if "keyerror" in text or "indexerror" in text:
        return [
            "Check whether the test input contains the expected key or index.",
            "Define and test behavior for missing or empty data.",
        ]
    if "timeout" in text:
        return [
            "Inspect blocking operations and test time limits.",
            "Use controlled test doubles for slow external dependencies where appropriate.",
        ]
    return [
        "Inspect the complete traceback and reproduce the failure in an isolated test environment.",
        "Add a focused regression test after identifying the root cause.",
    ]


def analyze_pytest_output(output: str) -> dict[str, Any]:
    """Summarize standard pytest terminal output; never runs tests or edits files."""
    if not isinstance(output, str):
        raise TypeError("output must be a string")

    summary_match = None
    for match in _SUMMARY.finditer(output):
        summary_match = match
    summary_text = summary_match.group(1) if summary_match else ""

    counts = {name: 0 for name in ("passed", "failed", "errors", "skipped", "xfailed", "xpassed")}
    if summary_text:
        for count, label in re.findall(
            r"(\d+)\s+(passed|failed|errors?|skipped|xfailed|xpassed)", summary_text
        ):
            normalized = "errors" if label.startswith("error") else label
            counts[normalized] += int(count)

    failures = []
    for match in _FAILED.finditer(output):
        nodeid, reason = match.groups()
        reason = (reason or "Failure details are not included in the summary line.").strip()
        failures.append({
            "node_id": nodeid.strip(),
            "reason": reason,
            "suggested_steps": _guidance(reason),
        })

    errors = []
    for match in _ERROR.finditer(output):
        nodeid, reason = match.groups()
        reason = (reason or "Collection or setup error; inspect the full traceback.").strip()
        errors.append({
            "node_id": nodeid.strip(),
            "reason": reason,
            "suggested_steps": _guidance(reason),
        })

    if not summary_text and not failures and not errors:
        status = "unrecognized_or_incomplete_output"
    elif counts["failed"] or counts["errors"] or failures or errors:
        status = "failures_detected"
    elif counts["passed"] or counts["skipped"] or counts["xfailed"] or counts["xpassed"]:
        status = "no_failures_reported"
    else:
        status = "summary_not_found"

    return {
        "status": status,
        "counts": counts,
        "failures": failures,
        "collection_or_setup_errors": errors,
        "summary_text": summary_text,
        "recommendations": [
            "Review each failure and its complete traceback before changing implementation code.",
            "Do not treat a passing test summary as proof of complete correctness.",
        ],
        "execution_performed": False,
        "files_modified": False,
        "limitations": [
            "Only standard pytest terminal summary lines are parsed; custom reporters may not be recognized.",
            "Failure reasons are heuristic hints, not a diagnosis of root cause.",
            "Provide the full traceback for more precise analysis.",
        ],
    }
