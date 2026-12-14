import pytest

from training.video_learning_adapter import ingest_video_captions


CAPTIONS = (
    "1\n00:00:01,000 --> 00:00:02,000\nFirst Blender step.\n\n"
    "2\n00:00:03,000 --> 00:00:04,000\nSecond Blender step.\n"
)


def test_caption_adapter_emits_common_pending_video_records():
    records = ingest_video_captions(
        CAPTIONS,
        source_id="blender-basics",
        title="Blender basics",
        source_url="https://example.org/video",
        license_name="Review required",
        language="en",
    )
    assert len(records) == 1
    record = records[0]
    assert record.source_type == "video"
    assert record.content == "First Blender step. Second Blender step."
    assert record.start_ms == 1000
    assert record.end_ms == 4000
    assert record.approved_for_training is False
    assert record.decision == "pending"


def test_caption_adapter_splits_long_content_without_losing_time_ranges():
    long_captions = (
        "1\n00:00:01,000 --> 00:00:02,000\n" + ("A" * 70) + "\n\n"
        "2\n00:00:03,000 --> 00:00:04,000\n" + ("B" * 70) + "\n"
    )
    records = ingest_video_captions(
        long_captions,
        source_id="blender-basics",
        title="Blender basics",
        source_url="https://example.org/video",
        license_name="Review required",
        language="en",
        max_chars=100,
    )
    assert len(records) == 2
    assert (records[0].start_ms, records[0].end_ms) == (1000, 2000)
    assert (records[1].start_ms, records[1].end_ms) == (3000, 4000)


def test_caption_adapter_rejects_invalid_source_url():
    with pytest.raises(ValueError, match="HTTP"):
        ingest_video_captions(
            CAPTIONS,
            source_id="x",
            title="x",
            source_url="file:///local",
            license_name="Review required",
            language="en",
        )


def test_caption_adapter_rejects_empty_or_oversized_input():
    with pytest.raises(ValueError, match="non-empty"):
        ingest_video_captions(
            " ", source_id="x", title="x", source_url="https://example.org",
            license_name="Review", language="en",
        )
    with pytest.raises(ValueError, match="character limit"):
        ingest_video_captions(
            "x" * 2_000_001, source_id="x", title="x",
            source_url="https://example.org", license_name="Review", language="en",
        )
