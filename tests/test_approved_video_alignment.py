import json

import pytest

from aria.learning_records import create_learning_record
from training.approved_video_alignment import (
    ApprovedAlignmentError,
    build_approved_alignment,
    export_approved_alignment,
)


def _record(kind, content, start, end):
    return create_learning_record(
        source_type=kind, source_id="course-01", title="Python course",
        content=content, source_url="https://example.org/course",
        license_name="Permission granted", language="en",
        start_ms=start, end_ms=end, processing_provenance=["test-provider:v1"],
    ).to_dict()


def _approved(item, reviewer="human"):
    item = dict(item)
    item["decision"] = "approved"
    item["approved_for_training"] = True
    item["upstream_sources_reviewed"] = True
    return {
        "record": item,
        "review_audit": {
            "reviewer": reviewer,
            "reviewed_at": "2026-12-15T10:00:00+00:00",
            "rationale": "Rights and content checked.",
            "rights_verified": True,
            "content_verified": True,
        },
    }


def _write(path, records):
    path.write_text(json.dumps({
        "schema_version": 1, "status": "human_review_complete",
        "training_performed": False, "records": records, "frames": [],
    }), encoding="utf-8")


def test_builds_alignment_only_from_fully_approved_records(tmp_path):
    path = tmp_path / "review.json"
    _write(path, [
        _approved(_record("audio", "Explains variables.", 1000, 2500)),
        _approved(_record("video", "Code editor shows a variable.", 1500, 1500)),
    ])
    result = build_approved_alignment(path)
    assert result["artifact_type"] == "approved_audio_visual_alignment"
    assert result["segments"][0]["alignment_status"] == "aligned"
    assert result["segments"][0]["visual_descriptions"] == ["Code editor shows a variable."]
    assert result["status"] == "aligned_pending_learning_validation"
    assert result["training_performed"] is False
    assert result["model_weights_modified"] is False


def test_rejects_pending_or_missing_audit_record(tmp_path):
    path = tmp_path / "review.json"
    _write(path, [_record("audio", "Transcript.", 0, 1000)])
    with pytest.raises(ApprovedAlignmentError, match="not been reviewed"):
        build_approved_alignment(path)


def test_rejects_approval_without_rights_and_content_checks(tmp_path):
    path = tmp_path / "review.json"
    item = _approved(_record("audio", "Transcript.", 0, 1000))
    item["review_audit"]["rights_verified"] = False
    _write(path, [item])
    with pytest.raises(ApprovedAlignmentError, match="complete review checks"):
        build_approved_alignment(path)


def test_rejects_mixed_source_ids(tmp_path):
    path = tmp_path / "review.json"
    audio = _record("audio", "Transcript.", 0, 1000)
    visual = _record("video", "Code visible.", 0, 0)
    visual["source_id"] = "other-course"
    _write(path, [_approved(audio), _approved(visual)])
    with pytest.raises(ApprovedAlignmentError, match="share exactly one source_id"):
        build_approved_alignment(path)


def test_export_does_not_overwrite_existing_file(tmp_path):
    source = tmp_path / "review.json"
    _write(source, [_approved(_record("audio", "Transcript.", 0, 1000))])
    output = tmp_path / "aligned.json"
    output.write_text("keep", encoding="utf-8")
    with pytest.raises(ApprovedAlignmentError, match="already exists"):
        export_approved_alignment(source, output)
    assert output.read_text(encoding="utf-8") == "keep"


def test_export_persists_alignment_without_training(tmp_path):
    source = tmp_path / "review.json"
    _write(source, [
        _approved(_record("audio", "Transcript.", 0, 1000)),
        _approved(_record("video", "Editor visible.", 0, 0)),
    ])
    output = tmp_path / "aligned.json"
    result = export_approved_alignment(source, output)
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved == result
    assert saved["training_performed"] is False
    assert saved["model_weights_modified"] is False


def test_explicitly_rejected_records_are_excluded_after_review(tmp_path):
    path = tmp_path / "review.json"
    rejected = _record("audio", "Do not use this transcript.", 0, 1000)
    rejected["decision"] = "rejected"
    rejected["upstream_sources_reviewed"] = True
    rejected_item = {
        "record": rejected,
        "review_audit": {
            "reviewer": "human",
            "reviewed_at": "2026-12-15T10:00:00+00:00",
            "rationale": "Content is inaccurate.",
            "rights_verified": False,
            "content_verified": False,
        },
    }
    _write(path, [
        rejected_item,
        _approved(_record("audio", "Approved transcript.", 1000, 2000)),
    ])
    result = build_approved_alignment(path)
    assert len(result["segments"]) == 1
    assert result["segments"][0]["transcript"] == "Approved transcript."


def test_rejects_report_not_marked_human_review_complete(tmp_path):
    path = tmp_path / "review.json"
    _write(path, [_approved(_record("audio", "Transcript.", 0, 1000))])
    report = json.loads(path.read_text(encoding="utf-8"))
    report["status"] = "pending_human_review"
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(ApprovedAlignmentError, match="full report"):
        build_approved_alignment(path)


def test_rejects_audit_without_rationale_or_timestamp(tmp_path):
    path = tmp_path / "review.json"
    item = _approved(_record("audio", "Transcript.", 0, 1000))
    item["review_audit"].pop("rationale")
    _write(path, [item])
    with pytest.raises(ApprovedAlignmentError, match="review rationale"):
        build_approved_alignment(path)


def test_rejects_non_boolean_review_checks(tmp_path):
    path = tmp_path / "review.json"
    item = _approved(_record("audio", "Transcript.", 0, 1000))
    item["review_audit"]["rights_verified"] = 1
    _write(path, [item])
    with pytest.raises(ApprovedAlignmentError, match="check values"):
        build_approved_alignment(path)
