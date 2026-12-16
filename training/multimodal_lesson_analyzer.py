"""Explicit contract for multimodal lesson analysis.

No default model is bundled. Without an injected, configured adapter this module
returns a clear not-configured result instead of inventing lesson content.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


class LessonAnalysisError(ValueError):
    """Raised when an analysis adapter returns malformed or unsupported output."""


@dataclass(frozen=True)
class LessonEvidence:
    evidence_id: str
    timestamp_seconds: float
    kind: str
    reference: str
    transcript_text: str | None = None


class LessonAnalyzer(Protocol):
    def analyze(self, evidence: list[dict[str, Any]]) -> dict[str, Any]:
        """Analyze supplied evidence and return a structured lesson draft."""


def build_evidence_packet(timeline: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert aligned timeline data into traceable evidence records.

    The packet contains references and transcript text only; it does not read
    image pixels or infer what the media depicts.
    """
    if not isinstance(timeline, dict):
        raise LessonAnalysisError("timeline must be an object")
    if timeline.get("interpretation_status") not in (None, "not_performed"):
        raise LessonAnalysisError("timeline interpretation status is not supported")
    records: list[dict[str, Any]] = []
    for event_index, event in enumerate(timeline.get("events", [])):
        if not isinstance(event, dict):
            raise LessonAnalysisError(f"event {event_index} must be an object")
        timestamp = event.get("timestamp_seconds")
        if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)):
            raise LessonAnalysisError(f"event {event_index} has invalid timestamp")
        if timestamp < 0:
            raise LessonAnalysisError(f"event {event_index} has negative timestamp")
        event_type = event.get("event_type")
        if event_type == "frame":
            reference = event.get("path")
            kind = "frame_reference"
            transcript_text = None
        elif event_type == "speech":
            reference = f"transcript:{event.get('source_index', event_index)}"
            kind = "transcript"
            transcript_text = event.get("text")
            if not isinstance(transcript_text, str) or not transcript_text.strip():
                raise LessonAnalysisError(f"speech event {event_index} has no text")
        else:
            raise LessonAnalysisError(f"event {event_index} has unsupported type")
        if not isinstance(reference, str) or not reference.strip():
            raise LessonAnalysisError(f"event {event_index} has no evidence reference")
        records.append({
            "evidence_id": f"e{event_index:06d}",
            "timestamp_seconds": float(timestamp),
            "kind": kind,
            "reference": reference,
            "transcript_text": transcript_text,
        })
    return records


def analyze_lesson(
    timeline: dict[str, Any],
    analyzer: LessonAnalyzer | None = None,
) -> dict[str, Any]:
    """Run a configured adapter, or return an honest unavailable state."""
    evidence = build_evidence_packet(timeline)
    if analyzer is None:
        return {
            "status": "not_configured",
            "lesson": None,
            "evidence_count": len(evidence),
            "message": "No multimodal lesson-analysis model is configured.",
            "training_approval": "not_approved",
        }

    raw = analyzer.analyze(evidence)
    if not isinstance(raw, dict):
        raise LessonAnalysisError("analyzer result must be an object")
    title = raw.get("title")
    summary = raw.get("summary")
    claims = raw.get("claims", [])
    if not isinstance(title, str) or not title.strip():
        raise LessonAnalysisError("lesson title must be non-empty")
    if not isinstance(summary, str) or not summary.strip():
        raise LessonAnalysisError("lesson summary must be non-empty")
    if not isinstance(claims, list):
        raise LessonAnalysisError("lesson claims must be a list")

    allowed_ids = {item["evidence_id"] for item in evidence}
    normalized_claims = []
    for index, claim in enumerate(claims):
        if not isinstance(claim, dict):
            raise LessonAnalysisError(f"claim {index} must be an object")
        statement = claim.get("statement")
        sources = claim.get("evidence_ids")
        if not isinstance(statement, str) or not statement.strip():
            raise LessonAnalysisError(f"claim {index} needs a statement")
        if not isinstance(sources, list) or not sources:
            raise LessonAnalysisError(f"claim {index} needs evidence_ids")
        if any(source_id not in allowed_ids for source_id in sources):
            raise LessonAnalysisError(f"claim {index} cites unknown evidence")
        normalized_claims.append({
            "statement": statement,
            "evidence_ids": list(dict.fromkeys(sources)),
        })

    return {
        "status": "draft_pending_review",
        "lesson": {
            "title": title.strip(),
            "summary": summary.strip(),
            "claims": normalized_claims,
        },
        "evidence": evidence,
        "training_approval": "not_approved",
    }
