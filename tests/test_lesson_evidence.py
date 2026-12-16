import pytest

from training.lesson_evidence import build_analysis_packet, validate_lesson_response


def _record(**overrides):
    record = {
        "source_id": "js-intro",
        "source_url": "https://youtu.be/example",
        "language": "en",
        "start_ms": 1000,
        "end_ms": 2500,
        "text": "A function groups reusable code.",
        "review_status": "pending",
        "approved_for_training": False,
    }
    record.update(overrides)
    return record


def _response():
    evidence = [{"start_ms": 1000, "end_ms": 2500, "quote": "function groups reusable code"}]
    return {
        "concepts": [{"name": "Function", "explanation": "A reusable block of code.", "evidence": evidence}],
        "examples": [{"code": "function greet() {}", "explanation": "Declares a function.", "evidence": evidence}],
        "exercises": [{"prompt": "Write a greeting function.", "expected_outcome": "A function declaration.", "evidence": evidence}],
        "uncertainties": [],
    }


def test_build_packet_preserves_source_and_timestamps():
    packet = build_analysis_packet([_record()])
    assert packet["source_id"] == "js-intro"
    assert packet["segments"][0]["start_ms"] == 1000
    assert packet["analysis_status"] == "not_run"
    assert packet["training_approval"] is False


def test_rejects_mixed_sources():
    with pytest.raises(ValueError, match="same source"):
        build_analysis_packet([_record(), _record(source_id="different")])


def test_rejects_transcript_marked_approved_or_reviewed():
    with pytest.raises(ValueError, match="review-only"):
        build_analysis_packet([_record(approved_for_training=True)])


def test_accepts_lesson_response_with_exact_timestamped_evidence():
    packet = build_analysis_packet([_record()])
    result = validate_lesson_response(packet, _response())
    assert result["review_status"] == "pending"
    assert result["approved_for_training"] is False
    assert result["learning_claim"] == "none"


def test_rejects_unsubstantiated_quote():
    packet = build_analysis_packet([_record()])
    response = _response()
    response["concepts"][0]["evidence"][0]["quote"] = "the moon is made of cheese"
    with pytest.raises(ValueError, match="do not match"):
        validate_lesson_response(packet, response)


def test_rejects_evidence_timestamp_outside_source_segment():
    packet = build_analysis_packet([_record()])
    response = _response()
    response["examples"][0]["evidence"][0]["start_ms"] = 0
    with pytest.raises(ValueError, match="do not match"):
        validate_lesson_response(packet, response)


def test_packet_preserves_fine_grained_caption_cues():
    record = _record(
        cues=[
            {"start_ms": 1000, "end_ms": 1600, "text": "A function groups"},
            {"start_ms": 1600, "end_ms": 2500, "text": "reusable code."},
        ]
    )
    packet = build_analysis_packet([record])
    assert packet["segments"][0]["cues"][1]["start_ms"] == 1600


def test_rejects_quote_with_timestamp_from_a_different_caption_cue():
    record = _record(
        cues=[
            {"start_ms": 1000, "end_ms": 1600, "text": "A function groups"},
            {"start_ms": 1600, "end_ms": 2500, "text": "reusable code."},
        ]
    )
    packet = build_analysis_packet([record])
    response = _response()
    response["concepts"][0]["evidence"] = [
        {"start_ms": 1000, "end_ms": 1500, "quote": "reusable code"}
    ]
    with pytest.raises(ValueError, match="do not match"):
        validate_lesson_response(packet, response)
