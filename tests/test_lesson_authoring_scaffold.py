import json

import pytest

from training.lesson_authoring_scaffold import (
    LessonAuthoringError,
    build_lesson_authoring_scaffold,
    export_lesson_authoring_scaffold,
)


def _pack():
    return {
        "schema_version": 1,
        "artifact_type": "lesson_evidence_cards",
        "source_id": "python-intro",
        "cards": [{
            "card_id": "python-intro:00000",
            "source_id": "python-intro",
            "start_ms": 1000,
            "end_ms": 2500,
            "transcript_evidence": "A variable stores a value.",
            "visual_evidence": ["The editor shows an assignment statement."],
            "authoring_status": "pending_human_authoring",
            "validated": False,
        }],
        "status": "evidence_pack_pending_authoring",
        "training_performed": False,
        "model_weights_modified": False,
    }


def test_scaffold_preserves_quotes_and_leaves_teaching_content_blank():
    result = build_lesson_authoring_scaffold(_pack())
    section = result["sections"][0]
    assert section["evidence_quotes"][0]["text"] == "A variable stores a value."
    assert section["evidence_quotes"][1]["source_card_id"] == "python-intro:00000"
    assert section["authoring_fields"]["concept_explanation"] is None
    assert section["authoring_fields"]["practice_questions"] == []
    assert section["validated"] is False
    assert result["training_performed"] is False
    assert result["model_weights_modified"] is False


@pytest.mark.parametrize("mutate", [
    lambda p: p.update(status="approved"),
    lambda p: p.update(training_performed=True),
    lambda p: p.update(source_id=""),
    lambda p: p.update(cards=[]),
    lambda p: p["cards"][0].update(validated=True),
    lambda p: p["cards"][0].update(source_id="other"),
    lambda p: p["cards"][0].update(card_id=""),
    lambda p: p["cards"][0].update(start_ms=-1),
    lambda p: p["cards"][0].update(transcript_evidence=""),
])
def test_rejects_invalid_evidence_pack(mutate):
    pack = _pack()
    mutate(pack)
    with pytest.raises(LessonAuthoringError):
        build_lesson_authoring_scaffold(pack)


def test_rejects_duplicate_card_ids():
    pack = _pack()
    pack["cards"].append(dict(pack["cards"][0]))
    with pytest.raises(LessonAuthoringError, match="duplicate"):
        build_lesson_authoring_scaffold(pack)


def test_export_is_atomic_and_no_overwrite(tmp_path):
    source, output = tmp_path / "evidence.json", tmp_path / "scaffold.json"
    source.write_text(json.dumps(_pack()), encoding="utf-8")
    result = export_lesson_authoring_scaffold(source, output)
    assert json.loads(output.read_text(encoding="utf-8")) == result
    with pytest.raises(LessonAuthoringError, match="already exists"):
        export_lesson_authoring_scaffold(source, output)


def test_rejects_symlink_input(tmp_path):
    source = tmp_path / "source.json"
    source.write_text(json.dumps(_pack()), encoding="utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(source)
    with pytest.raises(LessonAuthoringError, match="regular file"):
        export_lesson_authoring_scaffold(link, tmp_path / "out.json")
