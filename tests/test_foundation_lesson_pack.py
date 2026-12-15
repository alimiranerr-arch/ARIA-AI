import json
from pathlib import Path

from aria.learning_engine import LearningEngine


def test_foundation_pack_loads_two_distinct_languages_and_assesses():
    pack = json.loads(Path("docs/learning/foundations_stage_001.json").read_text(encoding="utf-8"))
    assert pack["status"] == "authored_content_not_yet_ingested_by_runtime"
    assert len(pack["lessons"]) == 2
    assert {lesson["language"] for lesson in pack["lessons"]} == {"Python", "JavaScript"}

    engine = LearningEngine(pass_percent=80)
    for lesson_data in pack["lessons"]:
        lesson = engine.add_lesson(lesson_data)
        assert len(lesson.examples) >= 3
        assert len(lesson.questions) == 5
        assert engine.teach(lesson.lesson_id)["language"] == lesson.language


def test_foundation_lessons_are_independently_assessable():
    pack = json.loads(Path("docs/learning/foundations_stage_001.json").read_text(encoding="utf-8"))
    for lesson_data in pack["lessons"]:
        engine = LearningEngine(pass_percent=80)
        lesson = engine.add_lesson(lesson_data)
        answers = {question.question_id: question.accepted_answers[0] for question in lesson.questions}
        result = engine.assess(lesson.lesson_id, answers)
        assert result.score_percent == 100
        assert result.passed is True
