"""Suggest test scenarios from Python source without executing it."""
from __future__ import annotations

import ast
from typing import Any


def suggest_python_tests(source: str) -> dict[str, Any]:
    """Return reviewable test-case ideas inferred from Python AST structure."""
    if not isinstance(source, str):
        raise TypeError("source must be a string")
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return {
            "valid_syntax": False,
            "syntax_error": {"message": exc.msg, "line": exc.lineno, "column": exc.offset},
            "suggestions": [],
            "execution_performed": False,
        }

    suggestions: list[dict[str, Any]] = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        positional = [*node.args.posonlyargs, *node.args.args]
        all_args = [arg.arg for arg in positional]
        defaults_start = len(positional) - len(node.args.defaults)
        required = all_args[:defaults_start]
        optional = all_args[defaults_start:]
        required += [arg.arg for arg in node.args.kwonlyargs if arg.arg not in {
            kw.arg for kw, default in zip(node.args.kwonlyargs, node.args.kw_defaults) if default is not None
        }]
        optional += [arg.arg for arg, default in zip(node.args.kwonlyargs, node.args.kw_defaults) if default is not None]

        cases = [{
            "name": "normal_input",
            "purpose": "Verify the function's expected behavior with representative valid inputs.",
            "inputs_to_define": all_args,
        }]
        if optional:
            cases.append({
                "name": "default_arguments",
                "purpose": "Call the function while omitting optional arguments to verify their defaults.",
                "inputs_to_define": required,
            })
        if all_args:
            cases.append({
                "name": "boundary_inputs",
                "purpose": "Check empty, minimum, maximum, and out-of-range values where the parameter type permits.",
                "inputs_to_define": all_args,
            })

        branch_count = sum(isinstance(item, (ast.If, ast.IfExp, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.Match)) for item in ast.walk(node))
        if branch_count:
            cases.append({
                "name": "control_flow_paths",
                "purpose": "Exercise alternate branches and exception-handling paths.",
                "inputs_to_define": all_args,
            })
        if any(isinstance(item, ast.Raise) for item in ast.walk(node)):
            cases.append({
                "name": "error_behavior",
                "purpose": "Verify documented exceptions for invalid inputs and failure conditions.",
                "inputs_to_define": all_args,
            })

        suggestions.append({
            "function": node.name,
            "line": node.lineno,
            "async": isinstance(node, ast.AsyncFunctionDef),
            "required_arguments": required,
            "optional_arguments": optional,
            "branch_count": branch_count,
            "cases": cases,
        })

    return {
        "valid_syntax": True,
        "syntax_error": None,
        "suggestions": sorted(suggestions, key=lambda item: item["line"]),
        "execution_performed": False,
        "scope": "static AST-based suggestions; generated tests require developer review and implementation",
    }
