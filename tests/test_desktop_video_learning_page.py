from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))

from PySide6.QtWidgets import QApplication

from aria_desktop.video_learning_page import VideoLearningPage


def _app():
    return QApplication.instance() or QApplication([])


def _valid_form(page, video):
    page.video_path.setText(str(video))
    page.source_id.setText("course-01")
    page.title.setText("Python lesson")
    page.source_url.setText("https://example.org/course")
    page.license_name.setText("Permission granted")
    page.language.setText("en")
    page.duration.setText("120")
    page.whisper_model.setText("small")
    page.vision_model.setText("llava")


def test_video_page_requires_explicit_permission(tmp_path):
    _app()
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"not decoded in this validation test")
    page = VideoLearningPage()
    _valid_form(page, video)
    page._start()
    assert "iznini onaylamalısın" in page.status.toPlainText()
    assert page.worker is None


def test_video_page_requires_source_metadata(tmp_path):
    _app()
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"sample")
    page = VideoLearningPage()
    _valid_form(page, video)
    page.authorization.setChecked(True)
    page.title.clear()
    page._start()
    assert "Video başlığı" in page.status.toPlainText()
    assert page.worker is None


def test_video_page_rejects_non_https_source(tmp_path):
    _app()
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"sample")
    page = VideoLearningPage()
    _valid_form(page, video)
    page.source_url.setText("http://example.org/course")
    page.authorization.setChecked(True)
    page._start()
    assert "HTTPS" in page.status.toPlainText()
    assert page.worker is None


def test_video_page_rejects_invalid_duration(tmp_path):
    _app()
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"sample")
    page = VideoLearningPage()
    _valid_form(page, video)
    page.duration.setText("900")
    page.authorization.setChecked(True)
    page._start()
    assert "1–600" in page.status.toPlainText()
    assert page.worker is None
