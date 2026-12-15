import json

import pytest

from training.lesson_validator import (
    LessonValidationError,
    validate_lesson_authoring_scaffold,
    validate_lesson_file,
)


def _scaffold():
    return {
        "schema_version": 1,
        "artifact_type": "lesson_authoring_scaffold",
        "source_id": "python-intro",
        "status": "pending_human_authoring",
        "training_performed": False,
        "model_weights_modified": False,
        "sections": [{
            "section_id": "section-00001",
            "source_card_ids": ["python-intro:00000"],
            "source_interval_ms": {"start": 0, "end": 5000},
            "evidence_quotes": [{
                "text": "A variable stores a value.",
                "source_card_id": "python-intro:00000",
                "evidence_type": "transcript",
            }],
            "authoring_fields": {
                "concept_explanation": {"text": "A variable names a stored value.", "source_card_ids": ["python-intro:00000"]},
                "learning_objectives": [{"text": "Explain a variable.", "source_card_ids": ["python-intro:00000"]}],
                "worked_example": {"prompt": "Identify the variable.", "solution": "x", "source_card_ids": ["python-intro:00000"]},
                "practice_questions": [{
                    "prompt": "What does a variable store?",
                    "expected_answer": "A value.",
                    "explanation": "The source states that it stores a value.",
                    "source_card_ids": ["python-intro:00000"],
                }],
                "answer_key": [{"answer": "A value.", "source_card_ids": ["python-intro:00000"]}],
            },
        }],
    }


def test_reports_structural_pass_but_requires_human_review():
    report = validate_lesson_authoring_scaffold(_scaffold())
    assert report["status"] == "structural_checks_passed_pending_human_semantic_review"
    assert report["human_semantic_review_required"] is True
    assert report["validated"] is False
    assert report["training_performed"] is False


@pytest.mark.parametrize("mutate", [
    lambda s: s.update(status="approved"),
    lambda s: s.update(model_weights_modified=True),
    lambda s: s["sections"][0]["authoring_fields"]["concept_explanation"].update(source_card_ids=["unknown"]),
    lambda s: s["sections"][0]["authoring_fields"]["practice_questions"][0].update(source_card_ids=[]),
    lambda s: s["sections"][0]["evidence_quotes"][0].update(source_card_id="unknown"),
    lambda s: s["sections"][0]["authoring_fields"].update(learning_objectives=[]),
    lambda s: s["sections"][0]["authoring_fields"].update(answer_key=[]),
    lambda s: s["sections"][0]["source_interval_ms"].update(end=-1),
])
def test_rejects_missing_or_untraceable_lesson_content(mutate):
    scaffold = _scaffold()
    mutate(scaffold)
    with pytest.raises(LessonValidationError):
        validate_lesson_authoring_scaffold(scaffold)


def test_rejects_duplicate_section_ids():
    scaffold = _scaffold()
    scaffold["sections"].append(dict(scaffold["sections"][0]))
    with pytest.raises(LessonValidationError, match="duplicate"):
        validate_lesson_authoring_scaffold(scaffold)


def test_file_validation_writes_report_without_overwrite(tmp_path):
    source, output = tmp_path / "lesson.json", tmp_path / "report.json"
    source.write_text(json.dumps(_scaffold()), encoding="utf-8")
    report = validate_lesson_file(source, output)
    assert json.loads(output.read_text(encoding="utf-8")) == report
    with pytest.raises(LessonValidationError, match="already exists"):
        validate_lesson_file(source, output)


def test_rejects_symlink_input(tmp_path):
    source = tmp_path / "source.json"
    source.write_text(json.dumps(_scaffold()), encoding="utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(source)
    with pytest.raises(LessonValidationError, match="regular file"):
        validate_lesson_file(link, tmp_path / "report.json")
