import json

import pytest

from aria.learning_records import create_learning_record
from training.video_review_store import (
    VideoReviewStoreError,
    load_video_review_report,
    review_video_report_record,
)


def make_record(content="Transcript segment"):
    return create_learning_record(
        source_type="audio", source_id="video-1", title="Course video",
        content=content, source_url="https://example.org/video",
        license_name="Permission granted", language="en",
        start_ms=0, end_ms=1000, processing_provenance=["stt:test:1"],
    ).to_dict()


def write_report(path, records=None):
    report = {
        "schema_version": 1,
        "status": "pending_human_review",
        "training_performed": False,
        "records": records if records is not None else [make_record()],
        "frames": [],
    }
    path.write_text(json.dumps(report), encoding="utf-8")
    return report


def test_review_report_requires_both_approval_checks(tmp_path):
    path = tmp_path / "report.json"
    write_report(path)
    with pytest.raises(VideoReviewStoreError, match="verified usage rights"):
        review_video_report_record(
            path, 0, reviewer="reviewer", decision="approved",
            rationale="Checked", rights_verified=True, content_verified=False,
        )
    assert load_video_review_report(path)["records"][0]["decision"] == "pending"


def test_review_persists_audit_and_does_not_train(tmp_path):
    path = tmp_path / "report.json"
    write_report(path)
    report = review_video_report_record(
        path, 0, reviewer="reviewer", decision="approved",
        rationale="Rights and transcript checked.",
        rights_verified=True, content_verified=True,
    )
    item = report["records"][0]
    assert item["record"]["approved_for_training"] is True
    assert item["review_audit"]["reviewer"] == "reviewer"
    assert item["review_audit"]["reviewed_at"]
    assert report["status"] == "human_review_complete"
    assert report["training_performed"] is False


def test_multiple_records_remain_pending_until_all_reviewed(tmp_path):
    path = tmp_path / "report.json"
    write_report(path, [make_record("one"), make_record("two")])
    report = review_video_report_record(
        path, 0, reviewer="reviewer", decision="rejected",
        rationale="Not permitted.", rights_verified=False, content_verified=True,
    )
    assert report["status"] == "pending_human_review"
    report = review_video_report_record(
        path, 1, reviewer="reviewer", decision="approved",
        rationale="Verified.", rights_verified=True, content_verified=True,
    )
    assert report["status"] == "human_review_complete"
    assert [x["record"]["decision"] for x in report["records"]] == ["rejected", "approved"]


def test_record_cannot_be_reviewed_twice(tmp_path):
    path = tmp_path / "report.json"
    write_report(path)
    review_video_report_record(
        path, 0, reviewer="reviewer", decision="rejected",
        rationale="Rights unclear.", rights_verified=False, content_verified=False,
    )
    with pytest.raises(VideoReviewStoreError, match="already has a review audit"):
        review_video_report_record(
            path, 0, reviewer="reviewer", decision="approved",
            rationale="Retry.", rights_verified=True, content_verified=True,
        )


def test_report_rejects_symlink_and_invalid_training_state(tmp_path):
    target = tmp_path / "target.json"
    write_report(target)
    link = tmp_path / "link.json"
    link.symlink_to(target)
    with pytest.raises(VideoReviewStoreError, match="non-symlink"):
        load_video_review_report(link)
    target.write_text(json.dumps({
        "schema_version": 1, "training_performed": True, "records": []
    }), encoding="utf-8")
    with pytest.raises(VideoReviewStoreError, match="schema or training"):
        load_video_review_report(target)


def test_report_rejects_tampered_record_content(tmp_path):
    path = tmp_path / "tampered.json"
    report = write_report(path)
    report["records"][0]["content"] = "Changed after extraction."
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(VideoReviewStoreError, match="hash does not match"):
        load_video_review_report(path)
