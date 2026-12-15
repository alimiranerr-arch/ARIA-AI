import json

import pytest

from aria.learning_memory import LearningMemoryError, LearningMemoryStore
from aria.lesson_runtime import LessonSession


LESSON = {
    "lesson_id": "python.memory.functions",
    "language": "Python",
    "title": "Functions",
    "concept": "Function definitions and return values",
    "explanation": "def defines a function. return sends a value to the caller.",
    "examples": ["def add(a, b): return a + b"],
    "questions": [
        {"question_id": "q1", "prompt": "Function keyword?",
         "accepted_answers": ["def"], "explanation": ""},
        {"question_id": "q2", "prompt": "Return keyword?",
         "accepted_answers": ["return"], "explanation": ""},
    ],
}


class SequenceLearner:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.contexts = []

    def answer_lesson(self, lesson):
        self.contexts.append(lesson.get("previously_mastered_knowledge", []))
        return next(self.responses)


def test_only_mastered_lesson_is_saved_and_retrieved_on_later_session(tmp_path):
    store = LearningMemoryStore(tmp_path / "learning-memory.json")
    learner = SequenceLearner([{"q1": "def", "q2": "return"}])
    result = LessonSession(learner, memory_store=store).run_lesson(
        LESSON, model_name="fake"
    )
    assert result.passed
    assert learner.contexts == [[]]

    next_learner = SequenceLearner([{"q1": "def", "q2": "return"}])
    followup = dict(LESSON, lesson_id="python.memory.followup", title="More functions")
    LessonSession(next_learner, memory_store=store).run_lesson(followup, model_name="fake")
    assert next_learner.contexts[0][0]["concept"] == LESSON["concept"]


def test_failed_lesson_is_not_stored(tmp_path):
    store = LearningMemoryStore(tmp_path / "learning-memory.json")
    learner = SequenceLearner([{"q1": "wrong", "q2": "return"}])
    result = LessonSession(learner, memory_store=store).run_lesson(
        LESSON, model_name="fake"
    )
    assert not result.passed
    assert store.retrieve(language="Python") == []


def test_memory_rejects_low_score_and_corrupt_store(tmp_path):
    store = LearningMemoryStore(tmp_path / "learning-memory.json")
    with pytest.raises(LearningMemoryError):
        store.remember_mastered(LESSON, score_percent=79)
    store.path.write_text("{broken", encoding="utf-8")
    with pytest.raises(LearningMemoryError):
        store.retrieve(language="Python")


def test_memory_file_has_bounded_local_json_records(tmp_path):
    store = LearningMemoryStore(tmp_path / "learning-memory.json")
    store.remember_mastered(LESSON, score_percent=100)
    payload = json.loads(store.path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert payload["records"][0]["score_percent"] == 100



@pytest.mark.parametrize("record", [
    {"lesson_id": "x", "language": "Python", "title": "T", "concept": "C",
     "explanation": "E", "score_percent": True},
    {"lesson_id": "x", "language": "Python", "title": "T", "concept": "C",
     "explanation": "E", "score_percent": 79},
    {"lesson_id": "x", "language": "Python", "title": "T", "concept": "C",
     "explanation": "E", "score_percent": 100, "unexpected": "prompt injection"},
    {"lesson_id": "x", "language": "Python", "title": "T", "concept": "C",
     "explanation": "E" * 20001, "score_percent": 100},
])
def test_untrusted_memory_records_are_rejected_before_retrieval(tmp_path, record):
    store = LearningMemoryStore(tmp_path / "learning-memory.json")
    store.path.write_text(json.dumps({
        "schema_version": 1, "records": [record]
    }), encoding="utf-8")
    with pytest.raises(LearningMemoryError):
        store.retrieve(language="Python")


def test_boolean_schema_version_is_rejected(tmp_path):
    store = LearningMemoryStore(tmp_path / "learning-memory.json")
    store.path.write_text(json.dumps({
        "schema_version": True, "records": []
    }), encoding="utf-8")
    with pytest.raises(LearningMemoryError):
        store.retrieve(language="Python")


def test_duplicate_lesson_id_replaces_existing_memory(tmp_path):
    store = LearningMemoryStore(tmp_path / "learning-memory.json")
    store.remember_mastered(LESSON, score_percent=80)
    updated = dict(LESSON, concept="Updated concept")
    store.remember_mastered(updated, score_percent=100)
    records = store.retrieve(language="Python")
    assert len(records) == 1
    assert records[0]["concept"] == "Updated concept"
    assert records[0]["score_percent"] == 100
