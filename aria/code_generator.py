"""Safe starter-code generation for ARIA's initial language set.

This module emits fixed function skeletons only. It never evaluates or compiles
generated source, and deliberately does not accept arbitrary code bodies.
"""
from __future__ import annotations

import keyword
import re
from collections.abc import Sequence

_LANGUAGE_ALIASES = {
    "python": "Python", "py": "Python",
    "javascript": "JavaScript", "js": "JavaScript", "node": "JavaScript",
    "typescript": "TypeScript", "ts": "TypeScript",
    "java": "Java", "swift": "Swift",
}
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_RESERVED = {
    "class", "function", "return", "var", "let", "const", "if", "else",
    "while", "for", "switch", "case", "new", "this", "public", "private",
    "static", "void", "int", "string", "null", "true", "false", "import",
}


def _validate_identifier(value: str, label: str, language: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"{label} must be a simple ASCII identifier")
    if value in _RESERVED or (language == "Python" and keyword.iskeyword(value)):
        raise ValueError(f"{label} cannot be a reserved keyword")
    return value


def generate_function(
    language: str,
    name: str,
    parameters: Sequence[str] = (),
) -> str:
    """Generate a minimal function skeleton for one of five supported languages.

    Parameters are names only; arbitrary source bodies are intentionally not
    accepted. The returned code is text and is never executed.
    """
    if not isinstance(language, str):
        raise ValueError("Unsupported language")
    normalized = _LANGUAGE_ALIASES.get(language.strip().lower())
    if normalized is None:
        raise ValueError(f"Unsupported language: {language}")
    function_name = _validate_identifier(name, "Function name", normalized)
    if isinstance(parameters, (str, bytes)) or not isinstance(parameters, Sequence):
        raise ValueError("parameters must be a sequence of identifier names")
    checked = [_validate_identifier(item, "Parameter", normalized) for item in parameters]
    if len(set(checked)) != len(checked):
        raise ValueError("Parameter names must be unique")

    if normalized == "Python":
        args = ", ".join(checked)
        return f"def {function_name}({args}):\\n    pass\\n"
    if normalized == "JavaScript":
        args = ", ".join(checked)
        return f"function {function_name}({args}) {{\\n  // TODO: implement\\n}}\\n"
    if normalized == "TypeScript":
        args = ", ".join(f"{item}: unknown" for item in checked)
        return f"function {function_name}({args}): unknown {{\\n  // TODO: implement\\n}}\\n"
    if normalized == "Java":
        args = ", ".join(f"Object {item}" for item in checked)
        return f"public static void {function_name}({args}) {{\\n    // TODO: implement\\n}}\\n"
    args = ", ".join(f"{item}: Any" for item in checked)
    return f"func {function_name}({args}) {{\\n    // TODO: implement\\n}}\\n"
