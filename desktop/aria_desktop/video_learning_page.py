"""Desktop UI for authorized, local-only video learning ingestion."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QTextEdit, QVBoxLayout, QWidget,
)

from training.local_video_providers import FasterWhisperSpeechProvider, OllamaVisionProvider
from training.video_ingestion_pipeline import process_authorized_local_video


class VideoIngestionWorker(QThread):
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, *, video_path: Path, source_id: str, title: str,
                 source_url: str, license_name: str, license_url: str | None,
                 language: str, duration_seconds: float, whisper_model: str,
                 vision_model: str, parent=None) -> None:
        super().__init__(parent)
        self.video_path = video_path
        self.source_id = source_id
        self.title = title
        self.source_url = source_url
        self.license_name = license_name
        self.license_url = license_url
        self.language = language
        self.duration_seconds = duration_seconds
        self.whisper_model = whisper_model
        self.vision_model = vision_model

    def run(self) -> None:
        try:
            root = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
            job_id = uuid.uuid4().hex
            report_path = root / "video-learning" / f"{job_id}.json"
            frames_dir = root / "video-learning" / "frames" / job_id
            speech = FasterWhisperSpeechProvider(self.whisper_model)
            vision = OllamaVisionProvider(self.vision_model)
            records, frames = process_authorized_local_video(
                self.video_path,
                source_id=self.source_id,
                title=self.title,
                source_url=self.source_url,
                license_name=self.license_name,
                license_url=self.license_url,
                language=self.language,
                speech_provider=speech,
                vision_provider=vision,
                frame_output_dir=frames_dir,
                duration_seconds=self.duration_seconds,
            )
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report = {
                "schema_version": 1,
                "status": "pending_human_review",
                "training_performed": False,
                "source": {
                    "id": self.source_id, "title": self.title,
                    "url": self.source_url, "license_name": self.license_name,
                    "license_url": self.license_url,
                    "local_file_name": self.video_path.name,
                },
                "processing": {
                    "speech_provider": speech.name,
                    "vision_provider": vision.name,
                    "record_count": len(records),
                    "frame_count": len(frames),
                },
                "records": [record.to_dict() for record in records],
                "frames": [
                    {"timestamp_ms": frame.timestamp_ms, "path": frame.path,
                     "sha256": frame.sha256, "size_bytes": frame.size_bytes}
                    for frame in frames
                ],
            }
            with report_path.open("x", encoding="utf-8") as handle:
                json.dump(report, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
            self.completed.emit(
                f"Video işlendi. {len(records)} kayıt, {len(frames)} kare.\n"
                f"Durum: insan incelemesi bekleniyor; kalıcı model eğitimi yapılmadı.\n"
                f"Rapor: {report_path}"
            )
        except Exception as exc:
            self.failed.emit(f"Video işleme başarısız: {type(exc).__name__}: {exc}")


class VideoLearningPage(QWidget):
    """Form validates consent and metadata before starting local inference."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(12)
        title = QLabel("Video ile öğrenme")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Yalnızca izinli yerel video dosyaları. YouTube indirmez; "
            "sonuçlar insan incelemesi için bekletilir."
        )
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        card = QFrame()
        card.setObjectName("Card")
        form = QFormLayout(card)
        form.setContentsMargins(20, 18, 20, 18)
        self.video_path = QLineEdit()
        self.video_path.setReadOnly(True)
        choose = QPushButton("Yerel video seç")
        choose.clicked.connect(self._choose_video)
        path_row = QHBoxLayout()
        path_row.addWidget(self.video_path, 1)
        path_row.addWidget(choose)
        path_wrap = QWidget()
        path_wrap.setLayout(path_row)
        form.addRow("Video dosyası", path_wrap)

        self.source_id = QLineEdit()
        self.title = QLineEdit()
        self.source_url = QLineEdit()
        self.license_name = QLineEdit()
        self.license_url = QLineEdit()
        self.language = QLineEdit("en")
        self.duration = QLineEdit("600")
        self.whisper_model = QLineEdit()\n        self.whisper_model.setPlaceholderText("C:/models/whisper-small-ct2")
        self.vision_model = QLineEdit("llava")
        for label, field in (
            ("Kaynak kimliği", self.source_id), ("Video başlığı", self.title),
            ("Kaynak HTTPS adresi", self.source_url),
            ("Kullanım izni / lisans", self.license_name),
            ("Lisans bağlantısı (isteğe bağlı)", self.license_url),
            ("Dil kodu", self.language), ("Süre (saniye)", self.duration),
            ("Yerel Whisper modeli", self.whisper_model),
            ("Yerel Ollama görsel modeli", self.vision_model),
        ):
            form.addRow(label, field)
        self.authorization = QCheckBox(
            "Bu videoyu işlemek için gerekli hak ve izne sahibim."
        )
        form.addRow(self.authorization)
        layout.addWidget(card)

        self.start_button = QPushButton("Yerel video analizini başlat")
        self.start_button.setObjectName("Primary")
        self.start_button.clicked.connect(self._start)
        layout.addWidget(self.start_button)
        self.status = QTextEdit()
        self.status.setReadOnly(True)
        self.status.setAcceptRichText(False)
        self.status.setPlaceholderText("İşlem durumu ve inceleme raporu burada görünür.")
        layout.addWidget(self.status, 1)
        note = QLabel(
            "Gizlilik: İşleme bu bilgisayardaki Faster-Whisper ve Ollama ile yapılır. "
            "Video otomatik olarak indirilmez veya model ağırlıklarına eklenmez."
        )
        note.setObjectName("Muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.worker = None

    def _choose_video(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "İzinli yerel video seç", "",
            "Video files (*.mp4 *.mov *.mkv *.webm *.avi *.m4v)"
        )
        if path:
            self.video_path.setText(path)

    def _start(self) -> None:
        video = Path(self.video_path.text())
        required = {
            "Kaynak kimliği": self.source_id.text().strip(),
            "Video başlığı": self.title.text().strip(),
            "Kaynak HTTPS adresi": self.source_url.text().strip(),
            "Kullanım izni / lisans": self.license_name.text().strip(),
            "Dil kodu": self.language.text().strip(),
            "Whisper modeli": self.whisper_model.text().strip(),
            "Ollama görsel modeli": self.vision_model.text().strip(),
        }
        missing = [key for key, value in required.items() if not value]
        if missing:
            self.status.setPlainText("Eksik alanlar: " + ", ".join(missing))
            return
        if not self.authorization.isChecked():
            self.status.setPlainText("Devam etmek için video işleme iznini onaylamalısın.")
            return
        if video.is_symlink() or not video.is_file():
            self.status.setPlainText("Geçerli bir yerel video dosyası seç.")
            return
        if not required["Kaynak HTTPS adresi"].startswith("https://"):
            self.status.setPlainText("Kaynak adresi HTTPS olmalı.")
            return
        try:
            duration = float(self.duration.text())
        except ValueError:
            self.status.setPlainText("Video süresi sayı olmalı.")
            return
        if not 0 < duration <= 600:
            self.status.setPlainText("Video süresi 1–600 saniye arasında olmalı.")
            return
        if self.worker is not None:
            self.status.setPlainText("Önceki video işleme oturumu hâlâ çalışıyor.")
            return

        self.start_button.setEnabled(False)
        self.status.setPlainText("Yerel modeller başlatılıyor; ses ve görüntü analiz ediliyor…")
        self.worker = VideoIngestionWorker(
            video_path=video,
            source_id=required["Kaynak kimliği"],
            title=required["Video başlığı"],
            source_url=required["Kaynak HTTPS adresi"],
            license_name=required["Kullanım izni / lisans"],
            license_url=self.license_url.text().strip() or None,
            language=required["Dil kodu"],
            duration_seconds=duration,
            whisper_model=required["Whisper modeli"],
            vision_model=required["Ollama görsel modeli"],
            parent=self,
        )
        self.worker.completed.connect(self.status.setPlainText)
        self.worker.failed.connect(self.status.setPlainText)
        self.worker.finished.connect(self._finished)
        self.worker.start()

    def _finished(self) -> None:
        self.start_button.setEnabled(True)
        if self.worker is not None:
            self.worker.deleteLater()
            self.worker = None
