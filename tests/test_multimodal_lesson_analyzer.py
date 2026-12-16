import pytest

from training.multimodal_lesson_analyzer import (
    LessonAnalysisError,
    analyze_lesson,
    build_evidence_packet,
)


TIMELINE = {
    "interpretation_status": "not_performed",
    "events": [
        {"timestamp_seconds": 0.5, "event_type": "frame", "path": "frames/000.jpg"},
        {"timestamp_seconds": 1.0, "event_type": "speech", "source_index": 0,
         "text": "Declare a variable."},
    ],
}


def test_builds_traceable_packet_without_interpreting_frames():
    packet = build_evidence_packet(TIMELINE)
    assert packet[0]["kind"] == "frame_reference"
    assert packet[0]["reference"] == "frames/000.jpg"
    assert packet[1]["kind"] == "transcript"
    assert packet[1]["transcript_text"] == "Declare a variable."


def test_missing_model_returns_not_configured_instead_of_fabricating_lesson():
    result = analyze_lesson(TIMELINE)
    assert result["status"] == "not_configured"
    assert result["lesson"] is None
    assert result["evidence_count"] == 2
    assert result["training_approval"] == "not_approved"


def test_adapter_draft_must_cite_known_evidence():
    class FakeAnalyzer:
        def analyze(self, evidence):
            return {
                "title": "Variables",
                "summary": "A short introduction.",
                "claims": [{"statement": "Variables store values.",
                            "evidence_ids": ["e000001"]}],
            }

    result = analyze_lesson(TIMELINE, FakeAnalyzer())
    assert result["status"] == "draft_pending_review"
    assert result["lesson"]["claims"][0]["evidence_ids"] == ["e000001"]
    assert result["training_approval"] == "not_approved"


def test_rejects_claims_with_unknown_evidence():
    class FakeAnalyzer:
        def analyze(self, evidence):
            return {
                "title": "Bad draft",
                "summary": "Invalid citation.",
                "claims": [{"statement": "Unsupported claim.",
                            "evidence_ids": ["not-real"]}],
            }

    with pytest.raises(LessonAnalysisError, match="unknown evidence"):
        analyze_lesson(TIMELINE, FakeAnalyzer())


def test_rejects_malformed_speech_event():
    timeline = {"events": [{"timestamp_seconds": 1, "event_type": "speech",
                            "source_index": 0, "text": " "}]}
    with pytest.raises(LessonAnalysisError, match="no text"):
        build_evidence_packet(timeline)


def test_rejects_unknown_event_type():
    with pytest.raises(LessonAnalysisError, match="unsupported type"):
        build_evidence_packet({
            "events": [{"timestamp_seconds": 1, "event_type": "mystery"}]
        })
