import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import aria.agent_video as video_module
from aria.agent_video import VideoIntake, VideoIntakeError


def test_extract_frames_returns_ffmpeg_presentation_timestamps(tmp_path: Path, monkeypatch):
    source = tmp_path / "lesson.mp4"
    source.write_bytes(b"placeholder-video")

    def fake_run(args, **_kwargs):
        if args[0] == "ffprobe":
            payload = {
                "streams": [{"codec_type": "video", "width": 1280, "height": 720}],
                "format": {"duration": "4.0"},
            }
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps(payload).encode("utf-8"),
                stderr=b"",
            )
        if args[0] == "ffmpeg":
            pattern = args[-1]
            Path(pattern.replace("%04d", "0001")).write_bytes(b"jpeg-one")
            Path(pattern.replace("%04d", "0002")).write_bytes(b"jpeg-two")
            return SimpleNamespace(
                returncode=0,
                stdout=b"",
                stderr=(
                    b"[Parsed_showinfo] n:0 pts:25 pts_time:0.250000\n"
                    b"[Parsed_showinfo] n:1 pts:275 pts_time:2.750000\n"
                ),
            )
        raise AssertionError("Unexpected subprocess")

    monkeypatch.setattr(video_module.subprocess, "run", fake_run)
    intake = VideoIntake(tmp_path)
    result = intake.extract_frames(
        "lesson.mp4", "frames", interval_seconds=2, max_frames=10
    )

    assert result["timestamps_seconds"] == [0.25, 2.75]
    assert result["frames"][0]["path"] == "frames/frame-0001.jpg"
    assert result["frames"][1]["timestamp_seconds"] == 2.75


def test_extract_frames_fails_if_exact_timestamps_are_missing(tmp_path: Path, monkeypatch):
    source = tmp_path / "lesson.mp4"
    source.write_bytes(b"placeholder-video")

    def fake_run(args, **_kwargs):
        if args[0] == "ffprobe":
            payload = {
                "streams": [{"codec_type": "video", "width": 640, "height": 480}],
                "format": {"duration": "4.0"},
            }
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps(payload).encode("utf-8"),
                stderr=b"",
            )
        pattern = args[-1]
        Path(pattern.replace("%04d", "0001")).write_bytes(b"jpeg-one")
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"no timestamps")

    monkeypatch.setattr(video_module.subprocess, "run", fake_run)
    intake = VideoIntake(tmp_path)

    with pytest.raises(VideoIntakeError, match="timestamps"):
        intake.extract_frames("lesson.mp4", "frames", max_frames=1)



def test_frame_sampling_spreads_across_long_video_within_budget(tmp_path: Path, monkeypatch):
    source = tmp_path / "long-lesson.mp4"
    source.write_bytes(b"placeholder-video")

    def fake_run(args, **_kwargs):
        if args[0] == "ffprobe":
            payload = {
                "streams": [{"codec_type": "video", "width": 1280, "height": 720}],
                "format": {"duration": "20.0"},
            }
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps(payload).encode("utf-8"),
                stderr=b"",
            )
        pattern = args[-1]
        timestamps = [0.0, 5.0, 10.0, 15.0]
        log = []
        for index, timestamp in enumerate(timestamps, start=1):
            Path(pattern.replace("%04d", f"{index:04d}")).write_bytes(b"jpeg")
            log.append(f"pts_time:{timestamp:.6f}".encode("ascii"))
        return SimpleNamespace(
            returncode=0, stdout=b"", stderr=b"\n".join(log)
        )

    monkeypatch.setattr(video_module.subprocess, "run", fake_run)
    intake = VideoIntake(tmp_path)
    result = intake.extract_frames(
        "long-lesson.mp4", "frames", interval_seconds=2, max_frames=4
    )

    assert result["requested_interval_seconds"] == 2
    assert result["interval_seconds"] == 5
    assert result["frame_count"] == 4
    assert result["timestamps_seconds"] == [0.0, 5.0, 10.0, 15.0]


def test_scene_aware_sampling_combines_uniform_and_scene_change_frames(tmp_path: Path, monkeypatch):
    source = tmp_path / "blender-lesson.mp4"
    source.write_bytes(b"placeholder-video")

    def fake_run(args, **_kwargs):
        if args[0] == "ffprobe":
            payload = {
                "streams": [{"codec_type": "video", "width": 1920, "height": 1080}],
                "format": {"duration": "20.0"},
            }
            return SimpleNamespace(
                returncode=0,
                stdout=json.dumps(payload).encode("utf-8"),
                stderr=b"",
            )

        pattern = args[-1]
        if "scene-changes" in pattern:
            timestamps = [5.0, 15.0]
            prefix = "scene"
        else:
            timestamps = [0.0, 10.0]
            prefix = "frame"
        log = []
        for index, timestamp in enumerate(timestamps, start=1):
            Path(pattern.replace("%04d", f"{index:04d}")).write_bytes(b"jpeg")
            log.append(f"pts_time:{timestamp:.6f}".encode("ascii"))
        return SimpleNamespace(
            returncode=0, stdout=b"", stderr=b"\\n".join(log)
        )

    monkeypatch.setattr(video_module.subprocess, "run", fake_run)
    result = VideoIntake(tmp_path).extract_frames_scene_aware(
        "blender-lesson.mp4", "analysis", interval_seconds=2, max_frames=4
    )

    assert result["sampling_strategy"] == "uniform_plus_scene_changes"
    assert result["frame_count"] == 4
    assert result["scene_frames_added"] == 2
    assert result["timestamps_seconds"] == [0.0, 5.0, 10.0, 15.0]
    assert [frame["kind"] for frame in result["frames"]] == [
        "uniform", "scene_change", "uniform", "scene_change"
    ]


def test_scene_aware_sampling_validates_scene_threshold(tmp_path: Path):
    source = tmp_path / "blender-lesson.mp4"
    source.write_bytes(b"placeholder-video")
    with pytest.raises(VideoIntakeError, match="scene_threshold"):
        VideoIntake(tmp_path).extract_frames_scene_aware(
            "blender-lesson.mp4", "analysis", scene_threshold=0.0
        )
