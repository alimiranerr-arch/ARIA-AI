import hashlib

import pytest

from aria.learning_records import create_learning_record


@pytest.mark.parametrize("source_type", ["pdf", "video", "audio", "text"])
def test_supported_sources_create_pending_records(source_type):
    record = create_learning_record(
        source_type=source_type,
        source_id="source-001",
        title="Intro lesson",
        content="  ARIA learning sample  ",
        license_name="Needs human review",
        source_url="https://example.org/lesson",
    )
    assert record.source_type == source_type
    assert record.content == "ARIA learning sample"
    assert record.content_sha256 == hashlib.sha256(
        b"ARIA learning sample"
    ).hexdigest()
    assert record.decision == "pending"
    assert record.approved_for_training is False
    assert record.upstream_sources_reviewed is False


def test_record_can_be_serialized_to_plain_dictionary():
    record = create_learning_record(
        source_type="text",
        source_id="notes-1",
        title="Notes",
        content="Hello",
        license_name="User supplied",
    )
    assert record.to_dict()["record_version"] == 1
    assert record.to_dict()["content"] == "Hello"


def test_rejects_unknown_source_type():
    with pytest.raises(ValueError, match="source_type"):
        create_learning_record(
            source_type="executable",
            source_id="x",
            title="X",
            content="text",
            license_name="unknown",
        )


@pytest.mark.parametrize("content", ["", "   "])
def test_rejects_empty_content(content):
    with pytest.raises(ValueError, match="content"):
        create_learning_record(
            source_type="text",
            source_id="x",
            title="X",
            content=content,
            license_name="unknown",
        )


def test_rejects_invalid_source_url():
    with pytest.raises(ValueError, match="HTTP"):
        create_learning_record(
            source_type="video",
            source_id="x",
            title="X",
            content="transcript",
            license_name="unknown",
            source_url="file:///private/data",
        )


def test_rejects_oversized_content():
    with pytest.raises(ValueError, match="character limit"):
        create_learning_record(
            source_type="audio",
            source_id="x",
            title="X",
            content="a" * 2_000_001,
            license_name="unknown",
        )

@pytest.mark.parametrize("field", ["start_ms", "end_ms"])
def test_rejects_boolean_timestamps(field):
    kwargs = {
        "source_type": "audio",
        "source_id": "audio-1",
        "title": "Audio",
        "content": "spoken words",
        "license_name": "User supplied",
        "start_ms": 0,
        "end_ms": 10,
    }
    kwargs[field] = True
    with pytest.raises(ValueError, match="integer"):
        create_learning_record(**kwargs)
