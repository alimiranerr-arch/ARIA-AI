import hashlib
import json
import subprocess
import threading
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


def test_turbo_runs_frame_and_audio_extraction_concurrently(tmp_path, monkeypatch):
    source = tmp_path / "lesson.mp4"
    source.write_bytes(b"valid-source")
    metadata = media_intake.VideoMetadata(
        str(source), source.stat().st_size, hashlib.sha256(b"valid-source").hexdigest(),
        10.0, 640, 480, "h264", "aac"
    )
    monkeypatch.setattr(media_intake.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    both_jobs_started = threading.Barrier(2)

    def fake_run(command, timeout):
        both_jobs_started.wait(timeout=3)
        output = Path(command[-1])
        output.parent.mkdir(parents=True, exist_ok=True)
        if "-vn" in command:
            output.write_bytes(b"wav")
        else:
            Path(str(output).replace("%04d", "0001")).write_bytes(b"frame")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(media_intake, "_run", fake_run)
    result = media_intake.extract_video_assets(
        metadata, tmp_path / "out", extraction_mode="turbo"
    )

    assert result["extraction_mode"] == "turbo"
    assert result["parallel_jobs"] == 2
    assert len(result["frames"]) == 1
    assert Path(result["audio_wav"]).read_bytes() == b"wav"


def test_extract_rejects_unknown_mode(tmp_path):
    source = tmp_path / "lesson.mp4"
    source.write_bytes(b"valid-source")
    metadata = media_intake.VideoMetadata(
        str(source), source.stat().st_size, hashlib.sha256(b"valid-source").hexdigest(),
        10.0, 640, 480, "h264", None
    )
    with pytest.raises(ValueError, match="extraction_mode"):
        media_intake.extract_video_assets(metadata, tmp_path / "out", extraction_mode="turbo-4x")



def test_scene_sampling_preserves_detected_timestamps(tmp_path, monkeypatch):
    source = tmp_path / "lesson.mp4"
    source.write_bytes(b"scene-source")
    metadata = media_intake.VideoMetadata(
        str(source), source.stat().st_size, hashlib.sha256(b"scene-source").hexdigest(),
        30.0, 640, 480, "h264", None
    )
    monkeypatch.setattr(media_intake.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    captured = {}

    def fake_run(command, timeout):
        captured["command"] = command
        output = Path(command[-1].replace("%04d", "0001"))
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"frame")
        Path(str(output).replace("0001", "0002")).write_bytes(b"frame-2")
        return subprocess.CompletedProcess(
            command, 0, stdout="",
            stderr="[Parsed_showinfo] pts_time:0.000000\\n[Parsed_showinfo] pts_time:12.500000\\n"
        )

    monkeypatch.setattr(media_intake, "_run", fake_run)
    result = media_intake.extract_video_assets(
        metadata, tmp_path / "scene-out", sampling_mode="scene", scene_threshold=0.3
    )

    assert any("select='eq(n,0)+gt(scene,0.3)'" in part for part in captured["command"])
    assert result["sampling_mode"] == "scene"
    assert result["scene_threshold"] == 0.3
    assert result["frame_timestamps_seconds"] == [0.0, 12.5]


def test_scene_sampling_rejects_invalid_threshold(tmp_path):
    source = tmp_path / "lesson.mp4"
    source.write_bytes(b"scene-source")
    metadata = media_intake.VideoMetadata(
        str(source), source.stat().st_size, hashlib.sha256(b"scene-source").hexdigest(),
        30.0, 640, 480, "h264", None
    )
    with pytest.raises(ValueError, match="scene_threshold"):
        media_intake.extract_video_assets(
            metadata, tmp_path / "out", sampling_mode="scene", scene_threshold=1.2
        )


def test_extract_rejects_unknown_sampling_mode(tmp_path):
    source = tmp_path / "lesson.mp4"
    source.write_bytes(b"scene-source")
    metadata = media_intake.VideoMetadata(
        str(source), source.stat().st_size, hashlib.sha256(b"scene-source").hexdigest(),
        30.0, 640, 480, "h264", None
    )
    with pytest.raises(ValueError, match="sampling_mode"):
        media_intake.extract_video_assets(metadata, tmp_path / "out", sampling_mode="smart")
