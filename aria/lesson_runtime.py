"""Executable lesson sessions for ARIA, with an optional loopback Ollama learner.

This provides an actual model-in-the-loop learning/evaluation path when a local
Ollama server is configured. It does not fine-tune model weights: knowledge is
provided in the lesson prompt and measured by a separate quiz.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

from aria.learning_engine import Assessment, LearningEngine, LessonError
from aria.learning_memory import LearningMemoryStore


MAX_RESPONSE_BYTES = 32_768
MAX_PROMPT_BYTES = 96_000
MAX_TIMEOUT_SECONDS = 120


class LearnerProviderError(RuntimeError):
    """Raised when the configured model cannot complete a lesson assessment."""


class LessonLearner(Protocol):
    def answer_lesson(self, lesson: dict[str, Any]) -> dict[str, str]: ...


def _loopback_origin(endpoint: str) -> str:
    if not isinstance(endpoint, str) or not endpoint:
        raise ValueError("Local Ollama endpoint is required")
    try:
        parsed = urlsplit(endpoint)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid Ollama endpoint") from exc
    host = (parsed.hostname or "").lower()
    if (parsed.scheme != "http" or host not in {"localhost", "127.0.0.1", "::1"}
        or parsed.username is not None or parsed.password is not None
        or parsed.path not in ("", "/") or parsed.query or parsed.fragment
        or (port is not None and not 1 <= port <= 65535)):
        raise ValueError("Ollama must use a plain HTTP loopback endpoint")
    authority = f"[{host}]" if ":" in host else host
    return f"http://{authority}:{port or 11434}"


class OllamaLessonLearner:
    """Ask a local Ollama model to study one lesson and answer its quiz."""

    def __init__(self, model: str, *, endpoint: str = "http://127.0.0.1:11434",
                 timeout_seconds: float = 60, opener: Any = None) -> None:
        if not isinstance(model, str) or not model.strip() or len(model) > 128:
            raise ValueError("A valid Ollama model name is required")
        if (isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 1 <= timeout_seconds <= MAX_TIMEOUT_SECONDS):
            raise ValueError("Timeout must be between 1 and 120 seconds")
        self.model = model.strip()
        self.endpoint = _loopback_origin(endpoint)
        self.timeout_seconds = float(timeout_seconds)
        self.opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def answer_lesson(self, lesson: dict[str, Any]) -> dict[str, str]:
        if not isinstance(lesson, dict):
            raise TypeError("lesson must be an object")
        questions = lesson.get("questions")
        if not isinstance(questions, list) or not questions:
            raise ValueError("lesson must contain quiz questions")
        prompt_data = {
            "language": lesson.get("language"),
            "title": lesson.get("title"),
            "concept": lesson.get("concept"),
            "explanation": lesson.get("explanation"),
            "examples": lesson.get("examples", []),
            "previously_mastered_knowledge": lesson.get("previously_mastered_knowledge", []),
            "questions": [{"question_id": q["question_id"], "prompt": q["prompt"]}
                          for q in questions],
        }
        prompt = (
            "Study the lesson content, then answer every quiz question using your "
            "own understanding. Return JSON only: an object mapping each exact "
            "question_id to a concise answer string. Do not copy hidden answer keys.\n"
            + json.dumps(prompt_data, ensure_ascii=False)
        )
        body_prompt = prompt.encode("utf-8")
        if len(body_prompt) > MAX_PROMPT_BYTES:
            raise LearnerProviderError("Lesson prompt exceeds the configured size limit")
        body = json.dumps({"model": self.model, "prompt": prompt, "stream": False,
                           "format": "json"}, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(self.endpoint + "/api/generate", data=body,
                                         headers={"Content-Type": "application/json"},
                                         method="POST")
        try:
            with self.opener.open(request, timeout=self.timeout_seconds) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raise LearnerProviderError("Model response exceeded the size limit")
            envelope = json.loads(raw.decode("utf-8"))
            answer_text = envelope.get("response") if isinstance(envelope, dict) else None
            if not isinstance(answer_text, str):
                raise LearnerProviderError("Model response envelope is invalid")
            answers = json.loads(answer_text)
            expected = {q["question_id"] for q in questions}
            if (not isinstance(answers, dict) or set(answers) != expected
                or any(not isinstance(value, str) for value in answers.values())):
                raise LearnerProviderError("Model must answer every quiz question exactly once")
            return answers
        except LearnerProviderError:
            raise
        except (urllib.error.URLError, TimeoutError, OSError, UnicodeDecodeError,
                json.JSONDecodeError, RecursionError) as exc:
            raise LearnerProviderError("Local Ollama lesson request failed") from exc


@dataclass(frozen=True)
class LessonSessionResult:
    lesson_id: str
    language: str
    model_name: str
    correct: int
    total: int
    score_percent: int
    passed: bool
    feedback: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LessonSession:
    """Load authored lessons, teach a model, assess it, and retain mastered knowledge."""

    def __init__(
        self,
        learner: LessonLearner,
        *,
        pass_percent: int = 80,
        memory_store: LearningMemoryStore | None = None,
    ) -> None:
        if not hasattr(learner, "answer_lesson"):
            raise TypeError("learner must implement answer_lesson")
        self.learner = learner
        self.engine = LearningEngine(pass_percent=pass_percent)
        self.memory_store = memory_store

    def run_lesson(self, lesson_data: dict[str, Any], *, model_name: str) -> LessonSessionResult:
        lesson = self.engine.add_lesson(lesson_data)
        public_lesson = self.engine.teach(lesson.lesson_id)
        if self.memory_store is not None:
            public_lesson["previously_mastered_knowledge"] = self.memory_store.retrieve(
                language=lesson.language
            )
        answers = self.learner.answer_lesson(public_lesson)
        assessment: Assessment = self.engine.assess(lesson.lesson_id, answers)
        if assessment.passed and self.memory_store is not None:
            self.memory_store.remember_mastered(
                {
                    "lesson_id": lesson.lesson_id,
                    "language": lesson.language,
                    "title": lesson.title,
                    "concept": lesson.concept,
                    "explanation": lesson.explanation,
                },
                score_percent=assessment.score_percent,
            )
        return LessonSessionResult(
            lesson_id=lesson.lesson_id,
            language=lesson.language,
            model_name=model_name,
            correct=assessment.correct,
            total=assessment.total,
            score_percent=assessment.score_percent,
            passed=assessment.passed,
            feedback=assessment.feedback,
        )

    def run_pack(self, pack_path: str | Path, *, model_name: str) -> list[LessonSessionResult]:
        try:
            pack = json.loads(Path(pack_path).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise LessonError("Lesson pack could not be read as valid UTF-8 JSON") from exc
        lessons = pack.get("lessons") if isinstance(pack, dict) else None
        if not isinstance(lessons, list) or not lessons:
            raise LessonError("Lesson pack must contain a non-empty lessons list")
        return [self.run_lesson(item, model_name=model_name) for item in lessons]
