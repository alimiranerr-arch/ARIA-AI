from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from training import run_video_ingestion


def _args(video, output, frames):
    return [
        "--video", str(video), "--authorized",
        "--source-id", "course-001", "--title", "Intro course",
        "--source-url", "https://example.com/course",
        "--license-name", "Permission granted", "--language", "en",
        "--duration-seconds", "20", "--output", str(output),
        "--frames-dir", str(frames), "--whisper-model", "local-whisper",
        "--ollama-model", "local-vision",
    ]


def test_cli_requires_explicit_authorization(tmp_path):
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"video")
    with pytest.raises(SystemExit) as exc:
        run_video_ingestion.main(_args(video, tmp_path / "out.json", tmp_path / "frames")[0:2]
                                 + _args(video, tmp_path / "out.json", tmp_path / "frames")[2:3]
                                 + _args(video, tmp_path / "out.json", tmp_path / "frames")[3:])
    assert exc.value.code == 2


def test_cli_writes_pending_review_report_without_training(tmp_path, monkeypatch):
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"video")
    output = tmp_path / "out.json"
    frames_dir = tmp_path / "frames"

    class FakeSpeech:
        name, version = "fake-stt", "1"

    class FakeVision:
        name, version = "fake-vision", "1"

    record = SimpleNamespace(
        source_type="audio",
        to_dict=lambda: {"decision": "pending", "approved_for_training": False},
    )
    frame = SimpleNamespace(timestamp_ms=0, path="frame.jpg", size_bytes=12, sha256="abc")

    monkeypatch.setattr(run_video_ingestion, "FasterWhisperSpeechProvider",
                        lambda *a, **k: FakeSpeech())
    monkeypatch.setattr(run_video_ingestion, "OllamaVisionProvider",
                        lambda *a, **k: FakeVision())
    monkeypatch.setattr(run_video_ingestion, "process_authorized_local_video",
                        lambda *a, **k: ([record], [frame]))

    assert run_video_ingestion.main(_args(video, output, frames_dir)) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["status"] == "pending_human_review"
    assert report["training_performed"] is False
    assert report["processing"]["audio_record_count"] == 1
    assert report["records"][0]["approved_for_training"] is False


def test_cli_refuses_to_overwrite_report(tmp_path):
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"video")
    output = tmp_path / "out.json"
    output.write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        run_video_ingestion.main(_args(video, output, tmp_path / "frames"))
    assert exc.value.code == 2
    assert output.read_text(encoding="utf-8") == "keep"


def test_cli_rejects_missing_local_video(tmp_path):
    with pytest.raises(SystemExit) as exc:
        run_video_ingestion.main(_args(tmp_path / "missing.mp4", tmp_path / "out.json",
                                       tmp_path / "frames"))
    assert exc.value.code == 2
