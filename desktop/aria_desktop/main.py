"""First ARIA Desktop shell; AI services are intentionally not simulated."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QMainWindow, QMessageBox, QPushButton, QSizePolicy,
    QStackedWidget, QTextEdit, QVBoxLayout, QWidget,
)

APP_NAME = "ARIA Desktop"
SUPPORTED_FILES = "Documents and images (*.pdf *.png *.jpg *.jpeg *.webp *.txt)"


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} · 0.1.0")
        self.resize(1120, 720)
        self.setMinimumSize(820, 560)
        self.setStyleSheet("""
            QWidget { background:#10131b; color:#e9edf5; font-family:'Segoe UI'; font-size:14px; }
            QFrame#Sidebar { background:#151a25; border-right:1px solid #252d3c; }
            QLabel#Brand { font-size:25px; font-weight:700; color:#8c9eff; padding:12px 4px; }
            QLabel#Subtle { color:#929bad; }
            QPushButton { background:#202838; border:1px solid #303c51; border-radius:9px; padding:10px 14px; text-align:left; }
            QPushButton:hover { background:#2a3650; }
            QPushButton#Primary { background:#6678ed; border:0; font-weight:600; text-align:center; }
            QPushButton#Primary:hover { background:#7889ff; }
            QTextEdit, QLineEdit, QListWidget { background:#171e2b; border:1px solid #30394b; border-radius:10px; padding:10px; }
            QFrame#Card { background:#171e2b; border:1px solid #293346; border-radius:14px; }
        """)
        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(230)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(18, 18, 18, 18)
        brand = QLabel("ARIA")
        brand.setObjectName("Brand")
        side.addWidget(brand)
        side.addWidget(QLabel("DESKTOP  ·  0.1.0"))
        side.addSpacing(22)
        self.chat_button = QPushButton("  ◈   Sohbet")
        self.files_button = QPushButton("  ▧   Dosyalar")
        self.settings_button = QPushButton("  ⚙   Ayarlar")
        for button in (self.chat_button, self.files_button, self.settings_button):
            side.addWidget(button)
        side.addStretch()
        side.addWidget(QLabel("İlk masaüstü önizlemesi", objectName="Subtle"))

        self.pages = QStackedWidget()
        self.pages.addWidget(self._chat_page())
        self.pages.addWidget(self._files_page())
        self.pages.addWidget(self._settings_page())
        self.chat_button.clicked.connect(lambda: self.pages.setCurrentIndex(0))
        self.files_button.clicked.connect(lambda: self.pages.setCurrentIndex(1))
        self.settings_button.clicked.connect(lambda: self.pages.setCurrentIndex(2))
        layout.addWidget(sidebar)
        layout.addWidget(self.pages, 1)
        self.setCentralWidget(root)

    def _chat_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(34, 28, 34, 26)
        title = QLabel("Sohbet")
        title.setStyleSheet("font-size:24px;font-weight:650;")
        layout.addWidget(title)
        intro = QFrame()
        intro.setObjectName("Card")
        intro_layout = QVBoxLayout(intro)
        welcome = QLabel("Merhaba, ben ARIA.")
        welcome.setStyleSheet("font-size:22px;font-weight:600;color:#a9b5ff;")
        intro_layout.addWidget(welcome)
        intro_layout.addWidget(QLabel(
            "Bu ilk masaüstü sürümüdür. Arayüz hazır; yapay zekâ çekirdeği henüz bağlanmadı."
        ))
        layout.addWidget(intro)
        self.messages = QTextEdit()
        self.messages.setReadOnly(True)
        self.messages.setPlaceholderText("Sohbet mesajların burada görünecek.")
        layout.addWidget(self.messages, 1)
        row = QHBoxLayout()
        self.prompt = QLineEdit()
        self.prompt.setPlaceholderText("ARIA'ya bir şey yaz… (çekirdek bağlantısı henüz yok)")
        self.prompt.returnPressed.connect(self._send_message)
        attach = QPushButton("Dosya ekle")
        attach.clicked.connect(self._choose_file)
        send = QPushButton("Gönder")
        send.setObjectName("Primary")
        send.clicked.connect(self._send_message)
        row.addWidget(attach)
        row.addWidget(self.prompt, 1)
        row.addWidget(send)
        layout.addLayout(row)
        return page

    def _files_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(34, 28, 34, 26)
        title = QLabel("Dosyalar")
        title.setStyleSheet("font-size:24px;font-weight:650;")
        layout.addWidget(title)
        layout.addWidget(QLabel("Bu sürüm dosya seçimini yerel olarak yapar; içerik analizi henüz etkin değildir."))
        self.file_list = QListWidget()
        layout.addWidget(self.file_list, 1)
        button = QPushButton("Dosya seç")
        button.clicked.connect(self._choose_file)
        layout.addWidget(button)
        return page

    def _settings_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(34, 28, 34, 26)
        title = QLabel("Ayarlar")
        title.setStyleSheet("font-size:24px;font-weight:650;")
        layout.addWidget(title)
        card = QFrame()
        card.setObjectName("Card")
        inner = QVBoxLayout(card)
        inner.addWidget(QLabel("ARIA Desktop · 0.1.0"))
        inner.addWidget(QLabel("Dil: Türkçe (ilk arayüz dili)"))
        inner.addWidget(QLabel("Tema: Koyu"))
        inner.addWidget(QLabel("Görsel yorumlama: Çekirdek bağlanana kadar kullanılamaz"))
        inner.addWidget(QLabel("Ses ve video: Henüz etkin değil"))
        inner.addWidget(QLabel("Gizlilik: Bu başlangıç sürümü mesajları bir sunucuya göndermez."))
        layout.addWidget(card)
        layout.addStretch()
        return page

    def _choose_file(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "ARIA'ya dosya ekle", "", SUPPORTED_FILES)
        for raw in paths:
            path = Path(raw)
            if hasattr(self, "file_list"):
                self.file_list.addItem(str(path))
            if hasattr(self, "messages"):
                self.messages.append(f"<span style='color:#9eacd0'>Dosya seçildi: {path.name}</span>")

    def _send_message(self) -> None:
        value = self.prompt.text().strip()
        if not value:
            return
        self.messages.append(f"<b>Sen:</b> {value}")
        self.messages.append(
            "<b>ARIA:</b> Masaüstü arayüzüm çalışıyor; sohbet çekirdeği henüz bağlanmadığı için "
            "şu anda gerçek yanıt üretemiyorum."
        )
        self.prompt.clear()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
