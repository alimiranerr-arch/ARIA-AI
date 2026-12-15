from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "desktop"))

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from aria_desktop.main import MainWindow
from aria_desktop.video_learning_page import VideoLearningPage


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def test_desktop_exposes_programming_learning_page(qapp):
    window = MainWindow()
    assert window.pages.count() == 5
    assert len(window.nav_buttons) == 5
    assert isinstance(window.pages.widget(3), VideoLearningPage)
    window.navigate(3)
    assert window.pages.currentIndex() == 3
    window.navigate(2)
    assert window.pages.currentIndex() == 2
    assert window.learning_model.text() == "qwen2.5-coder:7b"
    assert any("kalıcı olarak eğitmez" in label.text() for label in window.findChildren(QLabel))
    window.close()
