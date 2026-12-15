import json

import pytest

from training.lesson_review import LessonReviewError, review_lesson, review_lesson_files
from training.lesson_validator import validate_lesson_authoring_scaffold


def _lesson():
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


def _review_args(**overrides):
    args = dict(
        reviewer="Human reviewer",
        decision="approved",
        rationale="Checked lesson meaning and every cited source.",
        content_verified=True,
        citations_verified=True,
    )
    args.update(overrides)
    return args


def test_approval_records_audit_and_hashes_without_training():
    lesson = _lesson()
    report = validate_lesson_authoring_scaffold(lesson)
    result = review_lesson(lesson, report, **_review_args())
    assert result["status"] == "human_review_approved"
    assert result["approved_for_learning"] is True
    assert len(result["lesson_sha256"]) == 64
    assert result["review_audit"]["reviewer"] == "Human reviewer"
    assert result["training_performed"] is False
    assert result["model_weights_modified"] is False


def test_rejection_is_audited_but_not_approved():
    result = review_lesson(
        _lesson(),
        validate_lesson_authoring_scaffold(_lesson()),
        **_review_args(decision="rejected", content_verified=False),
    )
    assert result["status"] == "human_review_rejected"
    assert result["approved_for_learning"] is False


@pytest.mark.parametrize("args", [
    {"content_verified": False},
    {"citations_verified": False},
])
def test_approval_requires_both_human_checks(args):
    with pytest.raises(LessonReviewError, match="requires content and citation"):
        review_lesson(_lesson(), validate_lesson_authoring_scaffold(_lesson()), **_review_args(**args))


def test_rejects_report_for_different_source_or_missing_section():
    lesson = _lesson()
    report = validate_lesson_authoring_scaffold(lesson)
    report["source_id"] = "different"
    with pytest.raises(LessonReviewError, match="source IDs"):
        review_lesson(lesson, report, **_review_args())
    report = validate_lesson_authoring_scaffold(lesson)
    report["sections"] = []
    with pytest.raises(LessonReviewError, match="does not cover"):
        review_lesson(lesson, report, **_review_args())


def test_rejects_invalid_state_and_missing_audit_fields():
    lesson = _lesson()
    report = validate_lesson_authoring_scaffold(lesson)
    lesson["training_performed"] = True
    with pytest.raises(LessonReviewError, match="training state"):
        review_lesson(lesson, report, **_review_args())
    lesson = _lesson()
    with pytest.raises(LessonReviewError, match="reviewer"):
        review_lesson(lesson, report, **_review_args(reviewer=" "))


def test_file_review_writes_no_overwrite_audit(tmp_path):
    lesson, report, output = tmp_path / "lesson.json", tmp_path / "validation.json", tmp_path / "review.json"
    source = _lesson()
    lesson.write_text(json.dumps(source), encoding="utf-8")
    report.write_text(json.dumps(validate_lesson_authoring_scaffold(source)), encoding="utf-8")
    result = review_lesson_files(lesson, report, output, **_review_args())
    assert json.loads(output.read_text(encoding="utf-8")) == result
    with pytest.raises(LessonReviewError, match="already exists"):
        review_lesson_files(lesson, report, output, **_review_args())


def test_rejects_symlink_input(tmp_path):
    source, report = tmp_path / "lesson.json", tmp_path / "validation.json"
    source.write_text(json.dumps(_lesson()), encoding="utf-8")
    report.write_text(json.dumps(validate_lesson_authoring_scaffold(_lesson())), encoding="utf-8")
    link = tmp_path / "lesson-link.json"
    link.symlink_to(source)
    with pytest.raises(LessonReviewError, match="regular non-symlink"):
        review_lesson_files(link, report, tmp_path / "review.json", **_review_args())
