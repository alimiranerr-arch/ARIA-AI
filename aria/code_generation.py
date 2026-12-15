"""Provider-neutral code generation and repair orchestration.

This module does not pretend to be an AI model. A real model/runtime adapter
must be injected. Generated source is never executed here; it is inspected
and returned for a separate, isolated execution service.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from aria.code_intelligence import (
    CodeAnalysis, CodeIntelligenceError, analyze_source,
)


class GenerationError(ValueError):
    """Raised when generation requests or model outputs are invalid."""


class CodeModelAdapter(Protocol):
    def generate(self, *, language: str, task: str, requirements: tuple[str, ...]) -> str: ...
    def repair(self, *, language: str, source: str, diagnostics: tuple[str, ...],
               requirements: tuple[str, ...]) -> str: ...


@dataclass(frozen=True)
class GenerationResult:
    language: str
    source: str
    analysis: CodeAnalysis
    repair_attempts: int
    ready_for_review: bool
    blockers: tuple[str, ...]


class CodeGenerationService:
    """Generate and statically inspect code through an explicitly supplied model."""

    SUPPORTED_LANGUAGES = {"python": "Python", "javascript": "JavaScript", "js": "JavaScript"}

    def __init__(self, adapter: CodeModelAdapter, *, max_repairs: int = 2,
                 max_output_chars: int = 100_000) -> None:
        if not callable(getattr(adapter, "generate", None)) or not callable(
            getattr(adapter, "repair", None)
        ):
            raise GenerationError("Adapter must implement generate() and repair()")
        if type(max_repairs) is not int or not 0 <= max_repairs <= 5:
            raise GenerationError("max_repairs must be an integer from 0 to 5")
        if type(max_output_chars) is not int or not 100 <= max_output_chars <= 200_000:
            raise GenerationError("max_output_chars must be between 100 and 200000")
        self.adapter = adapter
        self.max_repairs = max_repairs
        self.max_output_chars = max_output_chars

    @classmethod
    def _language(cls, value: str) -> str:
        if not isinstance(value, str):
            raise GenerationError("Language must be text")
        try:
            return cls.SUPPORTED_LANGUAGES[value.casefold().strip()]
        except KeyError as exc:
            raise GenerationError(f"No generation policy for {value!r}") from exc

    @staticmethod
    def _validate_request(task: str, requirements: tuple[str, ...]) -> None:
        if not isinstance(task, str) or not task.strip() or len(task) > 8_000:
            raise GenerationError("Task must be non-empty text of at most 8000 characters")
        if not isinstance(requirements, tuple) or not requirements or any(
            not isinstance(item, str) or not item.strip() or len(item) > 1_000
            for item in requirements
        ):
            raise GenerationError("Requirements must be a non-empty tuple of bounded text")

    def generate(self, *, language: str, task: str,
                 requirements: tuple[str, ...]) -> GenerationResult:
        normalized = self._language(language)
        self._validate_request(task, requirements)
        source = self.adapter.generate(
            language=normalized, task=task, requirements=requirements
        )
        attempts = 0
        blockers: list[str] = []
        while True:
            if not isinstance(source, str) or not source.strip():
                raise GenerationError("Model returned empty or non-text source")
            if len(source) > self.max_output_chars:
                raise GenerationError("Generated source exceeds configured output limit")
            try:
                analysis = analyze_source(normalized, source)
            except CodeIntelligenceError as exc:
                raise GenerationError(str(exc)) from exc
            blockers = [d.message for d in analysis.diagnostics if d.severity in {"error", "warning"}]
            if analysis.valid_syntax is None:
                blockers.append("Full syntax parser unavailable; manual/parser validation required.")
            if not blockers or attempts >= self.max_repairs:
                break
            repaired = self.adapter.repair(
                language=normalized,
                source=source,
                diagnostics=tuple(blockers),
                requirements=requirements,
            )
            if repaired == source:
                blockers.append("Repair adapter returned unchanged source.")
                break
            source = repaired
            attempts += 1

        return GenerationResult(
            language=normalized,
            source=source,
            analysis=analysis,
            repair_attempts=attempts,
            ready_for_review=not blockers,
            blockers=tuple(blockers),
        )
