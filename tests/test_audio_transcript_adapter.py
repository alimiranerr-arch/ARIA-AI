import pytest

from training.audio_transcript_adapter import audio_segments_to_learning_records


def _convert(segments):
    return audio_segments_to_learning_records(
        segments,
        source_id="meeting-audio-01",
        title="Authorized audio transcript",
        source_url="https://example.com/audio",
        license_name="User-provided permission",
        language="tr",
        engine_name="test-stt",
        engine_version="1.2",
    )


def test_converts_timestamped_transcript_to_pending_audio_records():
    records = _convert([
        {"start_ms": 0, "end_ms": 1250, "text": "Merhaba."},
        {"start_ms": 1300, "end_ms": 2500, "text": "Dersimize başlayalım."},
    ])
    assert [record.source_type for record in records] == ["audio", "audio"]
    assert [(record.start_ms, record.end_ms) for record in records] == [(0, 1250), (1300, 2500)]
    assert all(record.approved_for_training is False for record in records)


@pytest.mark.parametrize("segment", [
    {"start_ms": -1, "end_ms": 100, "text": "bad"},
    {"start_ms": 100, "end_ms": 50, "text": "bad"},
    {"start_ms": True, "end_ms": 100, "text": "bad"},
])
def test_rejects_invalid_timestamps(segment):
    with pytest.raises(ValueError, match="timestamp"):
        _convert([segment])


def test_rejects_out_of_order_segments():
    with pytest.raises(ValueError, match="out of order"):
        _convert([
            {"start_ms": 1000, "end_ms": 1200, "text": "second"},
            {"start_ms": 500, "end_ms": 700, "text": "first"},
        ])


def test_rejects_empty_transcript_and_empty_text():
    with pytest.raises(ValueError, match="no segments"):
        _convert([])
    with pytest.raises(ValueError, match="non-empty"):
        _convert([{"start_ms": 0, "end_ms": 100, "text": "  "}])


def test_records_stt_engine_provenance():
    record = _convert([{"start_ms": 0, "end_ms": 100, "text": "test"}])[0]
    assert "speech_to_text:test-stt:1.2" in record.upstream_sources_reviewed
