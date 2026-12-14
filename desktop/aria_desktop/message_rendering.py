"""Safe plain-text rendering helpers for the ARIA desktop chat."""
from __future__ import annotations

from PySide6.QtGui import QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QTextEdit


def append_plain_message(view: QTextEdit, role: str, message: str) -> None:
    """Append a labelled message without interpreting its contents as HTML.

    Both the role and message are inserted as literal text. Only the role label
    receives formatting through QTextCharFormat.
    """
    cursor = view.textCursor()
    cursor.movePosition(QTextCursor.MoveOperation.End)

    if not view.document().isEmpty():
        cursor.insertBlock()

    label_format = QTextCharFormat()
    label_format.setFontWeight(QFont.Weight.Bold)
    cursor.insertText(f"{role}: ", label_format)
    cursor.insertText(str(message))

    view.setTextCursor(cursor)
    view.ensureCursorVisible()
