import json

import pytest

from training.lesson_evidence_cards import (
    LessonEvidenceError,
    build_lesson_evidence_cards,
    export_lesson_evidence_cards,
)


def _artifact():
    return {
        "schema_version": 1,
        "artifact_type": "approved_audio_visual_alignment",
        "source_id": "course-1",
        "review_audit": [
            {"record_sha256": "a" * 64, "reviewer": "reviewer", "reviewed_at": "2026-12-15T10:00:00Z"},
            {"record_sha256": "b" * 64, "reviewer": "reviewer", "reviewed_at": "2026-12-15T10:00:00Z"},
        ],
        "segments": [{
            "source_id": "course-1", "start_ms": 100, "end_ms": 900,
            "transcript": "A variable stores a value.",
            "visual_descriptions": ["An editor shows a variable assignment."],
            "audio_record_ids": ["a" * 64], "visual_record_ids": ["b" * 64],
            "alignment_status": "aligned",
        }],
        "status": "aligned_pending_learning_validation",
        "training_performed": False, "model_weights_modified": False,
    }


def test_builds_evidence_cards_without_claiming_learning():
    result = build_lesson_evidence_cards(_artifact())
    assert result["cards"][0]["transcript_evidence"] == "A variable stores a value."
    assert result["cards"][0]["authoring_status"] == "pending_human_authoring"
    assert result["cards"][0]["validated"] is False
    assert result["training_performed"] is False
    assert result["model_weights_modified"] is False


@pytest.mark.parametrize("mutate", [
    lambda x: x.update(status="pending_human_review"),
    lambda x: x.update(training_performed=True),
    lambda x: x.update(review_audit=[]),
    lambda x: x.update(source_id=""),
    lambda x: x.update(segments=[]),
    lambda x: x["segments"][0].update(start_ms=-1),
    lambda x: x["segments"][0].update(transcript=""),
    lambda x: x["segments"][0].update(audio_record_ids=[]),
    lambda x: x["segments"][0].update(source_id="other"),
])
def test_rejects_invalid_or_unreviewed_alignment(mutate):
    artifact = _artifact()
    mutate(artifact)
    with pytest.raises(LessonEvidenceError):
        build_lesson_evidence_cards(artifact)


def test_export_is_atomic_and_does_not_overwrite(tmp_path):
    source = tmp_path / "alignment.json"
    output = tmp_path / "cards.json"
    source.write_text(json.dumps(_artifact()), encoding="utf-8")
    result = export_lesson_evidence_cards(source, output)
    assert json.loads(output.read_text(encoding="utf-8")) == result
    with pytest.raises(LessonEvidenceError, match="already exists"):
        export_lesson_evidence_cards(source, output)


def test_rejects_symlink_input(tmp_path):
    source = tmp_path / "real.json"
    source.write_text(json.dumps(_artifact()), encoding="utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(source)
    with pytest.raises(LessonEvidenceError, match="regular file"):
        export_lesson_evidence_cards(link, tmp_path / "out.json")


def test_rejects_segment_record_not_covered_by_review_audit():
    artifact = _artifact()
    artifact["segments"][0]["visual_record_ids"] = ["c" * 64]
    with pytest.raises(LessonEvidenceError, match="absent from the review audit"):
        build_lesson_evidence_cards(artifact)


def test_rejects_malformed_review_digest():
    artifact = _artifact()
    artifact["review_audit"][0]["record_sha256"] = "not-a-digest"
    with pytest.raises(LessonEvidenceError, match="invalid SHA-256"):
        build_lesson_evidence_cards(artifact)
