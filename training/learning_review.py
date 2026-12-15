"""Explicit human review gate for extracted ARIA learning records."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone

from aria.learning_records import LearningRecord


@dataclass(frozen=True)
class LearningReview:
    record: LearningRecord
    reviewer: str
    reviewed_at: str
    rationale: str
    rights_verified: bool
    content_verified: bool


def review_learning_record(
    record: LearningRecord,
    *,
    reviewer: str,
    decision: str,
    rationale: str,
    rights_verified: bool,
    content_verified: bool,
) -> LearningReview:
    """Return an audited immutable decision; approval requires both checks."""
    if not isinstance(record, LearningRecord):
        raise ValueError("record must be a LearningRecord")
    if record.decision != "pending" or record.approved_for_training:
        raise ValueError("only pending, unapproved records can be reviewed")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ValueError("reviewer is required")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ValueError("review rationale is required")
    if not isinstance(decision, str) or decision not in {"approved", "rejected"}:
        raise ValueError("decision must be approved or rejected")
    if type(rights_verified) is not bool or type(content_verified) is not bool:
        raise ValueError("review checks must be explicit booleans")
    if decision == "approved" and not (rights_verified and content_verified):
        raise ValueError("approval requires verified usage rights and content")
    reviewed = replace(
        record,
        decision=decision,
        approved_for_training=(decision == "approved"),
        upstream_sources_reviewed=True,
    )
    return LearningReview(
        record=reviewed,
        reviewer=reviewer.strip(),
        reviewed_at=datetime.now(timezone.utc).isoformat(),
        rationale=rationale.strip(),
        rights_verified=rights_verified,
        content_verified=content_verified,
    )
