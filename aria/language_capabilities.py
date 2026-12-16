"""Evidence-based capability map for ARIA's current programming-language tools.

This registry describes implemented code paths, not model mastery. It is kept
separate from training/video-source records so a listed tutorial never counts
as learned knowledge.
"""
from __future__ import annotations

from copy import deepcopy

from aria.code_intelligence import supported_languages


# These flags mirror the actual current integrations in development_assistant,
# code_generator, code_review, and the Python-only AST/test-planning modules.
_LANGUAGE_CAPABILITIES = {
    "Python": {
        "language_detection": True,
        "structural_analysis": True,
        "static_review": True,
        "starter_code_generation": True,
        "ast_analysis": True,
        "test_suggestions": True,
        "pytest_scaffold": True,
        "compile_or_execute": False,
        "video_lessons_processed": False,
        "model_trained_on_lessons": False,
    },
    "JavaScript": {
        "language_detection": True,
        "structural_analysis": True,
        "static_review": True,
        "starter_code_generation": True,
        "ast_analysis": False,
        "test_suggestions": False,
        "pytest_scaffold": False,
        "compile_or_execute": False,
        "video_lessons_processed": False,
        "model_trained_on_lessons": False,
    },
    "TypeScript": {
        "language_detection": True,
        "structural_analysis": True,
        "static_review": True,
        "starter_code_generation": True,
        "ast_analysis": False,
        "test_suggestions": False,
        "pytest_scaffold": False,
        "compile_or_execute": False,
        "video_lessons_processed": False,
        "model_trained_on_lessons": False,
    },
    "Java": {
        "language_detection": True,
        "structural_analysis": True,
        "static_review": True,
        "starter_code_generation": True,
        "ast_analysis": False,
        "test_suggestions": False,
        "pytest_scaffold": False,
        "compile_or_execute": False,
        "video_lessons_processed": False,
        "model_trained_on_lessons": False,
    },
    "Swift": {
        "language_detection": True,
        "structural_analysis": True,
        "static_review": True,
        "starter_code_generation": True,
        "ast_analysis": False,
        "test_suggestions": False,
        "pytest_scaffold": False,
        "compile_or_execute": False,
        "video_lessons_processed": False,
        "model_trained_on_lessons": False,
    },
}


def get_language_capabilities(language: str | None = None) -> dict:
    """Return an honest snapshot for one language or all implemented languages.

    Unknown languages are reported as unsupported instead of inheriting a
    generic capability profile. Returned mappings are copies.
    """
    if language is None:
        return {
            name: deepcopy(_LANGUAGE_CAPABILITIES[name])
            for name in supported_languages()
            if name in _LANGUAGE_CAPABILITIES
        }

    normalized = language.strip().lower() if isinstance(language, str) else ""
    aliases = {
        "py": "Python", "python": "Python",
        "js": "JavaScript", "javascript": "JavaScript", "node": "JavaScript",
        "ts": "TypeScript", "typescript": "TypeScript",
        "java": "Java", "swift": "Swift",
    }
    canonical = aliases.get(normalized)
    if canonical not in _LANGUAGE_CAPABILITIES or canonical not in supported_languages():
        return {"language": language, "supported": False, "capabilities": {}}
    return {
        "language": canonical,
        "supported": True,
        "capabilities": deepcopy(_LANGUAGE_CAPABILITIES[canonical]),
    }


def language_learning_status() -> dict:
    """Summarize implementation vs. actual video-based learning."""
    profiles = get_language_capabilities()
    return {
        "implemented_language_count": len(profiles),
        "video_lessons_processed_language_count": sum(
            any(profile["video_lessons_processed"] for profile in profiles.values())
            for _ in [0]
        ),
        "model_trained_on_lessons": False,
        "languages": profiles,
        "warning": (
            "These are deterministic code-tool capabilities, not proof of "
            "independent programming mastery or video-based model training."
        ),
    }
