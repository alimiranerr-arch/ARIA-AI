import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from training import media_intake


def test_inspect_video_records_metadata_and_hash(tmp_path, monkeypatch):
    source = tmp_path / "lesson.mp4"
    source.write_bytes(b"test-video")
    monkeypatch.setattr(media_intake.shutil, "which", lambda _: "/usr/bin/ffprobe")

    def fake_run(command, timeout):
        return subprocess.CompletedProcess(
            command, 0,
            stdout=json.dumps({
                "format": {"duration": "42.5"},
                "streams": [
                    {"codec_type": "video", "codec_name": "h264", "width": 1280, "height": 720},
                    {"codec_type": "audio", "codec_name": "aac"},
                ],
            }),
            stderr="",
        )

    monkeypatch.setattr(media_intake, "_run", fake_run)
    result = media_intake.inspect_video(source)
    assert result.duration_seconds == 42.5
    assert result.sha256 == hashlib.sha256(b"test-video").hexdigest()
    assert result.audio_codec == "aac"


def test_inspect_rejects_unsupported_file(tmp_path):
    source = tmp_path / "lesson.txt"
    source.write_text("not video")
    with pytest.raises(ValueError, match="Unsupported"):
        media_intake.inspect_video(source)


def test_extract_rejects_changed_source(tmp_path, monkeypatch):
    source = tmp_path / "lesson.mp4"
    source.write_bytes(b"original")
    metadata = media_intake.VideoMetadata(
        str(source), len(b"original"), hashlib.sha256(b"original").hexdigest(),
        10.0, 640, 480, "h264", None
    )
    source.write_bytes(b"modified")
    monkeypatch.setattr(media_intake.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    with pytest.raises(ValueError, match="changed"):
        media_intake.extract_video_assets(metadata, tmp_path / "out")


def test_extract_rejects_same_size_content_change(tmp_path, monkeypatch):
    source = tmp_path / "lesson.mp4"
    original = b"original"
    source.write_bytes(original)
    metadata = media_intake.VideoMetadata(
        str(source), len(original), hashlib.sha256(original).hexdigest(),
        10.0, 640, 480, "h264", None
    )
    source.write_bytes(b"modified")
    assert source.stat().st_size == metadata.size_bytes
    monkeypatch.setattr(media_intake.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    with pytest.raises(ValueError, match="content changed"):
        media_intake.extract_video_assets(metadata, tmp_path / "out")


def test_extract_validates_frame_limits(tmp_path):
    metadata = media_intake.VideoMetadata(
        str(tmp_path / "x.mp4"), 1, "hash", 10.0, 640, 480, "h264", None
    )
    with pytest.raises(ValueError, match="max_frames"):
        media_intake.extract_video_assets(metadata, tmp_path, max_frames=121)
