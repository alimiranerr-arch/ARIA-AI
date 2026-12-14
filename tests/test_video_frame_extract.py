from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import pytest

from training.video_frame_extract import extract_video_frames


def test_extracts_bounded_timestamped_frames(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    output = tmp_path / "frames"

    def fake_run(command, **kwargs):
        Path(command[-1]).write_bytes(b"jpeg-frame")
        return None

    with patch("training.video_frame_extract.shutil.which", return_value="/usr/bin/ffmpeg"), patch(
        "training.video_frame_extract.subprocess.run", side_effect=fake_run
    ) as run:
        frames = extract_video_frames(
            source, output, duration_seconds=11, interval_seconds=5, max_frames=3
        )

    assert [frame.timestamp_ms for frame in frames] == [0, 5000, 10000]
    assert all(Path(frame.path).is_file() for frame in frames)
    assert all(frame.sha256 == sha256(Path(frame.path).read_bytes()).hexdigest() for frame in frames)
    assert run.call_count == 3
    assert all(call.kwargs["shell"] is False for call in run.call_args_list)


def test_rejects_unsupported_or_unbounded_input(tmp_path):
    source = tmp_path / "clip.exe"
    source.write_bytes(b"data")
    with pytest.raises(ValueError, match="extension"):
        extract_video_frames(source, tmp_path / "frames", duration_seconds=5)

    source = tmp_path / "clip.mp4"
    source.write_bytes(b"data")
    with pytest.raises(ValueError, match="duration"):
        extract_video_frames(source, tmp_path / "frames", duration_seconds=900)


def test_requires_ffmpeg(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    with patch("training.video_frame_extract.shutil.which", return_value=None):
        with pytest.raises(RuntimeError, match="ffmpeg"):
            extract_video_frames(source, tmp_path / "frames", duration_seconds=2)


def test_rejects_frame_count_over_limit(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    with patch("training.video_frame_extract.shutil.which", return_value="/usr/bin/ffmpeg"):
        with pytest.raises(ValueError, match="max_frames"):
            extract_video_frames(source, tmp_path / "frames", duration_seconds=10, max_frames=25)


def test_rejects_boolean_and_non_finite_timing_values(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    with patch("training.video_frame_extract.shutil.which", return_value="/usr/bin/ffmpeg"):
        for duration in (True, float("inf"), float("nan")):
            with pytest.raises(ValueError, match="duration"):
                extract_video_frames(source, tmp_path / "frames", duration_seconds=duration)
        for interval in (True, float("inf"), float("nan")):
            with pytest.raises(ValueError, match="interval"):
                extract_video_frames(
                    source, tmp_path / "frames", duration_seconds=5, interval_seconds=interval
                )


def test_refuses_to_overwrite_existing_frame(tmp_path):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    output = tmp_path / "frames"
    output.mkdir()
    existing = output / "frame_001_0ms.jpg"
    existing.write_bytes(b"keep-me")

    def fake_run(command, **kwargs):
        Path(command[-1]).write_bytes(b"new-frame")
        return None

    with patch("training.video_frame_extract.shutil.which", return_value="/usr/bin/ffmpeg"), patch(
        "training.video_frame_extract.subprocess.run", side_effect=fake_run
    ):
        with pytest.raises(FileExistsError, match="overwrite"):
            extract_video_frames(source, output, duration_seconds=2)

    assert existing.read_bytes() == b"keep-me"
