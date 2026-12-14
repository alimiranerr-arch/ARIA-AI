from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "desktop"))

import pytest
from PySide6.QtWidgets import QApplication, QTextEdit

from aria_desktop.message_rendering import append_plain_message


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def test_html_and_script_payload_are_rendered_as_literal_text(qapp):
    view = QTextEdit()
    append_plain_message(view, "Sen", '<img src=x onerror=alert(1)><script>alert("x")</script>')

    assert view.toPlainText() == 'Sen: <img src=x onerror=alert(1)><script>alert("x")</script>'
    assert "<img" not in view.toHtml()
    assert "<script>" not in view.toHtml()
    assert "&lt;script&gt;" in view.toHtml()


def test_role_is_also_inserted_as_literal_text(qapp):
    view = QTextEdit()
    append_plain_message(view, "<b>ARIA</b>", "Merhaba")

    assert view.toPlainText() == "<b>ARIA</b>: Merhaba"
    assert "&lt;b&gt;ARIA&lt;/b&gt;" in view.toHtml()


def test_multiple_messages_keep_separate_lines(qapp):
    view = QTextEdit()
    append_plain_message(view, "Sen", "Birinci")
    append_plain_message(view, "ARIA", "İkinci")

    assert view.toPlainText() == "Sen: Birinci\nARIA: İkinci"


def test_multiline_and_unicode_content_is_preserved(qapp):
    view = QTextEdit()
    message = "Türkçe: ğüşiöç\nİkinci satır 🚀"
    append_plain_message(view, "Sen", message)

    assert view.toPlainText() == f"Sen: {message}"
