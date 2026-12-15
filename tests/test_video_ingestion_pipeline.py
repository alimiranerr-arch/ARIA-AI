from pathlib import Path
from types import SimpleNamespace

import pytest

from training.video_ingestion_pipeline import process_authorized_local_video


class FakeSpeech:
    name = "fake-stt"
    version = "1.0"

    def transcribe(self, video_path, *, language):
        assert video_path.name == "lesson.mp4"
        assert language == "en"
        return [{"start_ms": 0, "end_ms": 1200, "text": "Variables store values."}]


class FakeVision:
    name = "fake-vision"
    version = "2.0"

    def describe_frame(self, frame_path, *, timestamp_ms):
        assert frame_path.name.startswith("frame_")
        return f"Visible editor frame at {timestamp_ms} ms."


def _run(tmp_path, *, speech=None, vision=None):
    video = tmp_path / "lesson.mp4"
    video.write_bytes(b"test-video-placeholder")
    frames_dir = tmp_path / "frames"

    def fake_extract(path, output, **kwargs):
        Path(output).mkdir(parents=True, exist_ok=True)
        frame_path = Path(output) / "frame_001_0ms.jpg"
        frame_path.write_bytes(b"fake-jpeg")
        return [SimpleNamespace(timestamp_ms=0, path=str(frame_path), sha256="a" * 64)]

    import training.video_ingestion_pipeline as pipeline
    original = pipeline.extract_video_frames
    pipeline.extract_video_frames = fake_extract
    try:
        return process_authorized_local_video(
            video,
            source_id="stage-001-python",
            title="Authorized lesson",
            source_url="https://example.org/lesson",
            license_name="Permission confirmed",
            license_url=None,
            language="en",
            speech_provider=speech or FakeSpeech(),
            vision_provider=vision or FakeVision(),
            frame_output_dir=frames_dir,
            duration_seconds=10,
        )
    finally:
        pipeline.extract_video_frames = original


def test_pipeline_creates_pending_timestamped_audio_and_visual_records(tmp_path):
    records, frames = _run(tmp_path)
    assert len(records) == 2
    audio, visual = records
    assert audio.source_type == "audio"
    assert audio.start_ms == 0 and audio.end_ms == 1200
    assert visual.source_type == "video"
    assert visual.start_ms == visual.end_ms == 0
    assert all(record.decision == "pending" for record in records)
    assert all(not record.approved_for_training for record in records)
    assert frames[0].timestamp_ms == 0


def test_pipeline_rejects_missing_local_video(tmp_path):
    with pytest.raises(ValueError, match="regular"):
        process_authorized_local_video(
            tmp_path / "missing.mp4",
            source_id="stage-001-python",
            title="Authorized lesson",
            source_url="https://example.org/lesson",
            license_name="Permission confirmed",
            license_url=None,
            language="en",
            speech_provider=FakeSpeech(),
            vision_provider=FakeVision(),
            frame_output_dir=tmp_path / "frames",
            duration_seconds=10,
        )


def test_pipeline_rejects_empty_vision_output(tmp_path):
    class EmptyVision(FakeVision):
        def describe_frame(self, frame_path, *, timestamp_ms):
            return "  "

    with pytest.raises(ValueError, match="empty frame description"):
        _run(tmp_path, vision=EmptyVision())


def test_pipeline_rejects_provider_without_provenance(tmp_path):
    class UnidentifiedVision:
        def describe_frame(self, frame_path, *, timestamp_ms):
            return "A frame."

    with pytest.raises(ValueError, match="name and version"):
        _run(tmp_path, vision=UnidentifiedVision())
