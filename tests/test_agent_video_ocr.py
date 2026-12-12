import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from aria.agent_video_ocr import MAX_TSV_BYTES, TesseractVideoOCR, VideoOCRError


def _jpeg_32x16():
    return (
        b"\xff\xd8"
        + b"\xff\xc0\x00\x11\x08\x00\x10\x00\x20\x03"
        + b"\x01\x11\x00\x02\x11\x00\x03\x11\x00"
        + b"\xff\xd9"
    )


def test_tesseract_ocr_returns_timestamp_and_normalized_word_boxes(tmp_path: Path, monkeypatch):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(_jpeg_32x16())
    tsv = (
        "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
        "5\t1\t1\t1\t1\t1\t8\t4\t16\t6\t92.5\tBevel\n"
    ).encode()

    def fake_run(args, **kwargs):
        assert args[0] == "tesseract"
        assert args[-1] == "tsv"
        assert kwargs["shell"] is False
        assert kwargs["stderr"] == subprocess.DEVNULL
        kwargs["stdout"].write(tsv)
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    ocr = TesseractVideoOCR(tmp_path)
    result = ocr.analyze_frames([{"path": "frame.jpg", "timestamp_seconds": 3.25}])

    assert result["observation_count"] == 1
    observation = result["observations"][0]
    assert observation["text"] == "Bevel"
    assert observation["timestamp_seconds"] == 3.25
    assert observation["bbox_normalized"] == [0.25, 0.25, 0.5, 0.375]


def test_tesseract_ocr_rejects_path_traversal(tmp_path: Path):
    ocr = TesseractVideoOCR(tmp_path)
    with pytest.raises(VideoOCRError, match="workspace-relative"):
        ocr.analyze_frames([{"path": "../secret.jpg", "timestamp_seconds": 1.0}])


def test_tesseract_ocr_rejects_invalid_jpeg(tmp_path: Path):
    frame = tmp_path / "bad.jpg"
    frame.write_bytes(b"not-a-jpeg")
    ocr = TesseractVideoOCR(tmp_path)
    with pytest.raises(VideoOCRError, match="valid JPEG"):
        ocr.analyze_frames([{"path": "bad.jpg", "timestamp_seconds": 0.0}])



def test_tesseract_ocr_rejects_oversized_tsv_without_memory_capture(tmp_path: Path, monkeypatch):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(_jpeg_32x16())

    def fake_run(args, **kwargs):
        kwargs["stdout"].write(b"x" * (MAX_TSV_BYTES + 1))
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    ocr = TesseractVideoOCR(tmp_path)
    with pytest.raises(VideoOCRError, match="output limit"):
        ocr.analyze_frames([{"path": "frame.jpg", "timestamp_seconds": 0.0}])
