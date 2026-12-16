import pytest

from training.media_timeline import TimelineInputError, align_media_timeline


def test_aligns_frames_inside_transcript_interval_and_sorts_events():
    result = align_media_timeline(
        [{"start": 1.0, "end": 3.0, "text": "Create a variable"}],
        [
            {"timestamp_seconds": 2.0, "path": "frames/002.jpg"},
            {"timestamp_seconds": 0.0, "path": "frames/000.jpg"},
        ],
    )
    assert result["segments"][0]["frame_association"] == "overlap"
    assert result["segments"][0]["frames"] == [
        {"timestamp_seconds": 2.0, "path": "frames/002.jpg"}
    ]
    assert [event["timestamp_seconds"] for event in result["events"]] == [0.0, 1.0, 2.0]
    assert result["unmatched_frames"] == [
        {"timestamp_seconds": 0.0, "path": "frames/000.jpg"}
    ]


def test_uses_nearest_context_only_inside_configured_window():
    result = align_media_timeline(
        [{"start": 5, "end": 6, "text": "Explain the loop"}],
        [{"timestamp_seconds": 7.5, "path": "frames/075.jpg"}],
        context_window_seconds=2,
    )
    assert result["segments"][0]["frame_association"] == "nearest_context"


def test_does_not_attach_distant_frame():
    result = align_media_timeline(
        [{"start": 5, "end": 6, "text": "Explain the loop"}],
        [{"timestamp_seconds": 10, "path": "frames/100.jpg"}],
        context_window_seconds=2,
    )
    assert result["segments"][0]["frame_association"] == "none"
    assert len(result["unmatched_frames"]) == 1


@pytest.mark.parametrize("bad", [-1, float("nan"), float("inf"), True, "2"])
def test_rejects_invalid_frame_timestamps(bad):
    with pytest.raises(TimelineInputError):
        align_media_timeline([], [{"timestamp_seconds": bad, "path": "frame.jpg"}])


def test_rejects_reversed_transcript_interval():
    with pytest.raises(TimelineInputError):
        align_media_timeline(
            [{"start": 3, "end": 2, "text": "invalid"}], []
        )


def test_marks_output_as_uninterpreted_and_not_training_approved():
    result = align_media_timeline([], [])
    assert result["interpretation_status"] == "not_performed"
    assert result["training_status"] == "not_approved"
