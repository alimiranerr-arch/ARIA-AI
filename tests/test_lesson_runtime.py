import json

import pytest

from aria.lesson_runtime import (
    LearnerProviderError,
    LessonSession,
    OllamaLessonLearner,
)


LESSON = {
    "lesson_id": "python.runtime.test",
    "language": "Python",
    "title": "Functions",
    "concept": "Function basics",
    "explanation": "def defines a function and return sends a value to the caller.",
    "examples": ["def double(x): return x * 2"],
    "questions": [
        {"question_id": "q1", "prompt": "Which keyword defines a function?",
         "accepted_answers": ["def"], "explanation": "def defines a function."},
        {"question_id": "q2", "prompt": "Which keyword returns a value?",
         "accepted_answers": ["return"], "explanation": "return sends a value back."},
    ],
}


class FakeLearner:
    def __init__(self, answers):
        self.answers = answers
        self.seen = None

    def answer_lesson(self, lesson):
        self.seen = lesson
        return self.answers


def test_session_teaches_model_without_exposing_answer_key_and_scores():
    learner = FakeLearner({"q1": "def", "q2": "return"})
    session = LessonSession(learner)
    result = session.run_lesson(LESSON, model_name="test-model")
    assert result.passed is True
    assert result.score_percent == 100
    assert learner.seen["questions"][0]["prompt"] == LESSON["questions"][0]["prompt"]
    assert "accepted_answers" not in learner.seen["questions"][0]


def test_session_fails_when_model_does_not_master_lesson():
    learner = FakeLearner({"q1": "function", "q2": "return"})
    result = LessonSession(learner).run_lesson(LESSON, model_name="test-model")
    assert result.passed is False
    assert result.score_percent == 50


def test_session_rejects_incomplete_model_answers():
    learner = FakeLearner({"q1": "def"})
    with pytest.raises(ValueError):
        LessonSession(learner).run_lesson(LESSON, model_name="test-model")


@pytest.mark.parametrize("endpoint", [
    "https://127.0.0.1:11434", "http://example.com:11434",
    "http://127.0.0.1:11434/path", "http://user:pass@localhost:11434",
])
def test_ollama_provider_rejects_non_loopback_or_unsafe_endpoint(endpoint):
    with pytest.raises(ValueError):
        OllamaLessonLearner("model", endpoint=endpoint)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return self.payload[:size]


class FakeOpener:
    def __init__(self, response):
        self.response = response
        self.request = None

    def open(self, request, timeout):
        self.request = request
        return self.response


def test_ollama_provider_parses_exact_quiz_answers():
    payload = json.dumps({"response": json.dumps({"q1": "def", "q2": "return"})}).encode()
    opener = FakeOpener(FakeResponse(payload))
    learner = OllamaLessonLearner("test-model", opener=opener)
    answers = learner.answer_lesson(LESSON)
    assert answers == {"q1": "def", "q2": "return"}
    assert opener.request.full_url == "http://127.0.0.1:11434/api/generate"


def test_ollama_provider_rejects_missing_question_answer():
    payload = json.dumps({"response": json.dumps({"q1": "def"})}).encode()
    learner = OllamaLessonLearner("test-model", opener=FakeOpener(FakeResponse(payload)))
    with pytest.raises(LearnerProviderError):
        learner.answer_lesson(LESSON)
