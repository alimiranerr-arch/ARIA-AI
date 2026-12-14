"""Structured lesson engine for ARIA's programming-language curriculum.

This engine teaches through authored lesson content and mastery checks. It does
not modify model weights or execute tutorial code.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable


class LessonError(ValueError):
    """Raised when a lesson or learner response is invalid."""


@dataclass(frozen=True)
class Question:
    question_id: str
    prompt: str
    accepted_answers: tuple[str, ...]
    explanation: str


@dataclass(frozen=True)
class Lesson:
    lesson_id: str
    language: str
    title: str
    concept: str
    explanation: str
    examples: tuple[str, ...]
    questions: tuple[Question, ...]


@dataclass(frozen=True)
class Assessment:
    lesson_id: str
    correct: int
    total: int
    score_percent: int
    passed: bool
    feedback: tuple[str, ...]


def lesson_from_dict(data: dict[str, Any]) -> Lesson:
    if not isinstance(data, dict):
        raise LessonError("Lesson must be an object")
    required = ("lesson_id", "language", "title", "concept", "explanation")
    if any(not isinstance(data.get(key), str) or not data[key].strip() for key in required):
        raise LessonError("Lesson metadata and teaching text are required")
    examples = data.get("examples", [])
    raw_questions = data.get("questions", [])
    if not isinstance(examples, list) or not all(isinstance(x, str) and x.strip() for x in examples):
        raise LessonError("examples must be a list of non-empty strings")
    if not isinstance(raw_questions, list) or not raw_questions:
        raise LessonError("A lesson must contain at least one assessment question")
    questions = []
    seen = set()
    for raw in raw_questions:
        if not isinstance(raw, dict):
            raise LessonError("Each question must be an object")
        qid, prompt = raw.get("question_id"), raw.get("prompt")
        answers = raw.get("accepted_answers")
        explanation = raw.get("explanation", "")
        if not isinstance(qid, str) or not qid or qid in seen:
            raise LessonError("Question IDs must be unique non-empty strings")
        if not isinstance(prompt, str) or not prompt.strip():
            raise LessonError("Question prompt is required")
        if not isinstance(answers, list) or not answers or not all(isinstance(a, str) and a.strip() for a in answers):
            raise LessonError("accepted_answers must contain at least one answer")
        if not isinstance(explanation, str):
            raise LessonError("Question explanation must be text")
        seen.add(qid)
        questions.append(Question(qid, prompt, tuple(answers), explanation))
    return Lesson(
        data["lesson_id"], data["language"], data["title"], data["concept"],
        data["explanation"], tuple(examples), tuple(questions)
    )


class LearningEngine:
    """Loads lessons, presents them, assesses answers, and tracks mastery."""

    def __init__(self, pass_percent: int = 80) -> None:
        if type(pass_percent) is not int or not 1 <= pass_percent <= 100:
            raise LessonError("pass_percent must be an integer from 1 to 100")
        self.pass_percent = pass_percent
        self._lessons: dict[str, Lesson] = {}
        self._mastery: dict[str, Assessment] = {}

    def add_lesson(self, data: dict[str, Any]) -> Lesson:
        lesson = lesson_from_dict(data)
        if lesson.lesson_id in self._lessons:
            raise LessonError("Lesson ID is already registered")
        self._lessons[lesson.lesson_id] = lesson
        return lesson

    def get_lesson(self, lesson_id: str) -> Lesson:
        try:
            return self._lessons[lesson_id]
        except KeyError as exc:
            raise LessonError("Unknown lesson") from exc

    def teach(self, lesson_id: str) -> dict[str, Any]:
        lesson = self.get_lesson(lesson_id)
        return {
            "lesson_id": lesson.lesson_id,
            "language": lesson.language,
            "title": lesson.title,
            "concept": lesson.concept,
            "explanation": lesson.explanation,
            "examples": list(lesson.examples),
            "questions": [
                {"question_id": q.question_id, "prompt": q.prompt}
                for q in lesson.questions
            ],
        }

    def assess(self, lesson_id: str, answers: dict[str, str]) -> Assessment:
        lesson = self.get_lesson(lesson_id)
        if not isinstance(answers, dict):
            raise LessonError("answers must be a mapping of question IDs to answers")
        expected_ids = {q.question_id for q in lesson.questions}
        if set(answers) != expected_ids or not all(isinstance(v, str) for v in answers.values()):
            raise LessonError("Answer every question exactly once using text answers")
        correct = 0
        feedback = []
        for question in lesson.questions:
            answer = answers[question.question_id].strip().casefold()
            accepted = {item.strip().casefold() for item in question.accepted_answers}
            is_correct = answer in accepted
            correct += int(is_correct)
            feedback.append(
                f"{question.question_id}: " +
                ("correct" if is_correct else "review") +
                (f" — {question.explanation}" if question.explanation else "")
            )
        total = len(lesson.questions)
        score = round(correct * 100 / total)
        result = Assessment(lesson_id, correct, total, score, score >= self.pass_percent, tuple(feedback))
        self._mastery[lesson_id] = result
        return result

    def mastery(self, lesson_id: str) -> Assessment | None:
        self.get_lesson(lesson_id)
        return self._mastery.get(lesson_id)

    def report(self) -> dict[str, Any]:
        return {
            "registered_lessons": len(self._lessons),
            "assessed_lessons": len(self._mastery),
            "mastered_lessons": sum(result.passed for result in self._mastery.values()),
            "pass_percent": self.pass_percent,
        }
