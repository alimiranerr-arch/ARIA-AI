import json

import pytest

from training.video_transcript_ingest import ingest_caption_file, parse_captions


def test_parse_srt_preserves_timestamps_and_text():
    cues = parse_captions(
        "1\n00:00:01,200 --> 00:00:02,500\nHello <i>world</i>!\n\n"
        "2\n00:00:03,000 --> 00:00:04,000\nNext cue.\n"
    )
    assert cues == [
        {"start_ms": 1200, "end_ms": 2500, "text": "Hello world!"},
        {"start_ms": 3000, "end_ms": 4000, "text": "Next cue."},
    ]


def test_rejects_reversed_timestamp():
    with pytest.raises(ValueError, match="precedes"):
        parse_captions("00:00:03,000 --> 00:00:02,000\nBad cue\n")


def test_ingest_writes_review_only_records(tmp_path):
    source = tmp_path / "captions.srt"
    output = tmp_path / "out" / "captions.jsonl"
    source.write_text(
        "1\n00:00:01,000 --> 00:00:02,000\nA small lesson.\n\n"
        "2\n00:00:03,000 --> 00:00:04,000\nAnother lesson.\n",
        encoding="utf-8",
    )
    count = ingest_caption_file(
        source, output, "python-intro", "https://youtu.be/example", "en", 100
    )
    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert count == 1
    assert rows[0]["start_ms"] == 1000
    assert rows[0]["end_ms"] == 4000
    assert rows[0]["approved_for_training"] is False
    assert rows[0]["review_status"] == "pending"


def test_requires_https_source_url(tmp_path):
    source = tmp_path / "captions.srt"
    source.write_text("00:00:01,000 --> 00:00:02,000\nCaption\n", encoding="utf-8")
    with pytest.raises(ValueError, match="HTTPS"):
        ingest_caption_file(source, tmp_path / "out.jsonl", "x", "http://bad", "en")
