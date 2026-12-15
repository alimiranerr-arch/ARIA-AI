from dataclasses import replace

import pytest

from aria.learning_records import create_learning_record
from training.learning_review import review_learning_record


def pending_record():
    return create_learning_record(
        source_type="audio", source_id="course-1", title="Lesson",
        content="A reviewed transcript.", source_url="https://example.org",
        license_name="Permission granted", language="en",
        start_ms=0, end_ms=1000,
    )


def test_approval_requires_rights_and_content_verification():
    with pytest.raises(ValueError, match="usage rights and content"):
        review_learning_record(
            pending_record(), reviewer="reviewer", decision="approved",
            rationale="Checked", rights_verified=True, content_verified=False,
        )


def test_approval_returns_audited_immutable_record():
    original = pending_record()
    result = review_learning_record(
        original, reviewer="human reviewer", decision="approved",
        rationale="Source rights and transcript verified.",
        rights_verified=True, content_verified=True,
    )
    assert result.record.decision == "approved"
    assert result.record.approved_for_training is True
    assert result.record.upstream_sources_reviewed is True
    assert result.reviewer == "human reviewer"
    assert result.reviewed_at
    assert original.decision == "pending"
    assert original.approved_for_training is False


def test_rejection_never_approves_record():
    result = review_learning_record(
        pending_record(), reviewer="reviewer", decision="rejected",
        rationale="Rights unclear.", rights_verified=False, content_verified=True,
    )
    assert result.record.decision == "rejected"
    assert result.record.approved_for_training is False
    assert result.record.upstream_sources_reviewed is True


def test_already_reviewed_record_cannot_be_reprocessed():
    reviewed = review_learning_record(
        pending_record(), reviewer="reviewer", decision="rejected",
        rationale="Not suitable.", rights_verified=False, content_verified=False,
    ).record
    with pytest.raises(ValueError, match="only pending"):
        review_learning_record(
            reviewed, reviewer="reviewer", decision="approved",
            rationale="Try again.", rights_verified=True, content_verified=True,
        )


def test_reviewer_and_rationale_are_mandatory():
    with pytest.raises(ValueError, match="reviewer"):
        review_learning_record(
            pending_record(), reviewer=" ", decision="approved",
            rationale="ok", rights_verified=True, content_verified=True,
        )
    with pytest.raises(ValueError, match="rationale"):
        review_learning_record(
            pending_record(), reviewer="reviewer", decision="approved",
            rationale=" ", rights_verified=True, content_verified=True,
        )
