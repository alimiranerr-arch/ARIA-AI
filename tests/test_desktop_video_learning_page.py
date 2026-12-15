from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))

from PySide6.QtWidgets import QApplication

from aria.learning_records import create_learning_record
from aria_desktop import video_learning_page
from aria_desktop.video_learning_page import VideoLearningPage, VideoReviewPanel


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


def _report(path):
    record = create_learning_record(
        source_type="audio", source_id="course-01", title="Python lesson",
        content="A transcript segment.", source_url="https://example.org/course",
        license_name="Permission granted", language="en",
        start_ms=1000, end_ms=2000, processing_provenance=["stt:test:1"],
    )
    path.write_text(json.dumps({
        "schema_version": 1,
        "status": "pending_human_review",
        "training_performed": False,
        "records": [record.to_dict()],
        "frames": [],
    }), encoding="utf-8")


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


def test_review_panel_loads_and_approves_a_record(tmp_path):
    _app()
    path = tmp_path / "review.json"
    _report(path)
    panel = VideoReviewPanel()
    panel.load_report(path)
    panel.reviewer.setText("Human reviewer")
    panel.rationale.setText("Rights and transcript checked.")
    panel.rights_verified.setChecked(True)
    panel.content_verified.setChecked(True)
    panel.review_selected("approved")
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["records"][0]["record"]["decision"] == "approved"
    assert saved["records"][0]["review_audit"]["reviewer"] == "Human reviewer"
    assert saved["training_performed"] is False
    assert "Kalıcı model eğitimi başlatılmadı" in panel.review_status.text()


def test_review_panel_blocks_approval_without_both_checks(tmp_path):
    _app()
    path = tmp_path / "review.json"
    _report(path)
    panel = VideoReviewPanel()
    panel.load_report(path)
    panel.reviewer.setText("Human reviewer")
    panel.rationale.setText("Checked.")
    panel.rights_verified.setChecked(True)
    panel.review_selected("approved")
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["records"][0]["decision"] == "pending"
    assert "verified usage rights" in panel.review_status.text()


def test_review_panel_requires_reviewer_and_rationale(tmp_path):
    _app()
    path = tmp_path / "review.json"
    _report(path)
    panel = VideoReviewPanel()
    panel.load_report(path)
    panel.review_selected("rejected")
    assert "zorunludur" in panel.review_status.text()


def test_review_panel_exports_alignment_without_training(tmp_path, monkeypatch):
    _app()
    path = tmp_path / "review.json"
    audio = create_learning_record(
        source_type="audio", source_id="course-01", title="Python lesson",
        content="Explains variables.", source_url="https://example.org/course",
        license_name="Permission granted", language="en",
        start_ms=1000, end_ms=2500, processing_provenance=["stt:test:v1"],
    ).to_dict()
    visual = create_learning_record(
        source_type="video", source_id="course-01", title="Python lesson",
        content="Editor displays a variable.", source_url="https://example.org/course",
        license_name="Permission granted", language="en",
        start_ms=1500, end_ms=1500, processing_provenance=["vision:test:v1"],
    ).to_dict()
    def approved(record):
        record.update({
            "decision": "approved", "approved_for_training": True,
            "upstream_sources_reviewed": True,
        })
        return {
            "record": record,
            "review_audit": {
                "reviewer": "Human reviewer",
                "reviewed_at": "2026-12-15T10:00:00+00:00",
                "rationale": "Verified.",
                "rights_verified": True, "content_verified": True,
            },
        }
    path.write_text(json.dumps({
        "schema_version": 1, "status": "human_review_complete",
        "training_performed": False,
        "records": [approved(audio), approved(visual)], "frames": [],
    }), encoding="utf-8")
    output = tmp_path / "aligned.json"
    monkeypatch.setattr(
        video_learning_page.QFileDialog, "getSaveFileName",
        lambda *args, **kwargs: (str(output), "ARIA alignment reports (*.json)"),
    )
    panel = VideoReviewPanel()
    panel.load_report(path)
    panel.export_alignment()
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["segments"][0]["alignment_status"] == "aligned"
    assert saved["training_performed"] is False
    assert "model eğitimi yapılmadı" in panel.review_status.text()
