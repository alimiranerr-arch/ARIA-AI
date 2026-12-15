"""Desktop UI for authorized, local-only video learning ingestion."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QTextEdit, QVBoxLayout, QWidget,
)

from training.local_video_providers import FasterWhisperSpeechProvider, OllamaVisionProvider
from training.video_ingestion_pipeline import process_authorized_local_video
from training.video_review_store import load_video_review_report, review_video_report_record
from training.approved_video_alignment import export_approved_alignment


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
        self.whisper_model = QLineEdit()
        self.whisper_model.setPlaceholderText("C:/models/whisper-small-ct2")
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
        self.review_panel = VideoReviewPanel(self)
        layout.addWidget(self.review_panel)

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


class VideoReviewPanel(QFrame):
    """Human review UI for a saved report; review never starts model training."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.report_path: Path | None = None
        self.report: dict | None = None
        self._record_indices: list[int] = []
        layout = QVBoxLayout(self)
        heading = QLabel("İnsan incelemesi")
        heading.setObjectName("SectionTitle")
        layout.addWidget(heading)
        intro = QLabel(
            "İşlenmiş video raporunu aç. Her ses/görüntü kaydını kontrol et; "
            "onay kalıcı model eğitimi başlatmaz."
        )
        intro.setWordWrap(True)
        intro.setObjectName("Muted")
        layout.addWidget(intro)

        row = QHBoxLayout()
        self.report_path_field = QLineEdit()
        self.report_path_field.setReadOnly(True)
        choose = QPushButton("Rapor aç")
        choose.clicked.connect(self._choose_report)
        row.addWidget(self.report_path_field, 1)
        row.addWidget(choose)
        layout.addLayout(row)

        self.record_selector = QComboBox()
        self.record_selector.currentIndexChanged.connect(self._show_selected)
        layout.addWidget(self.record_selector)
        self.record_content = QTextEdit()
        self.record_content.setReadOnly(True)
        self.record_content.setAcceptRichText(False)
        self.record_content.setPlaceholderText("Seçilen kayıt burada görüntülenir.")
        self.record_content.setMaximumHeight(130)
        layout.addWidget(self.record_content)

        form = QFormLayout()
        self.reviewer = QLineEdit()
        self.reviewer.setPlaceholderText("İnceleyen kişinin adı")
        self.rationale = QLineEdit()
        self.rationale.setPlaceholderText("Karar gerekçesi")
        form.addRow("İnceleyen", self.reviewer)
        form.addRow("Gerekçe", self.rationale)
        layout.addLayout(form)
        self.rights_verified = QCheckBox("Kaynağın kullanım haklarını doğruladım.")
        self.content_verified = QCheckBox("Transkript / görüntü açıklamasını doğruladım.")
        layout.addWidget(self.rights_verified)
        layout.addWidget(self.content_verified)

        actions = QHBoxLayout()
        self.approve_button = QPushButton("Onayla")
        self.reject_button = QPushButton("Reddet")
        self.approve_button.clicked.connect(lambda: self.review_selected("approved"))
        self.reject_button.clicked.connect(lambda: self.review_selected("rejected"))
        actions.addWidget(self.approve_button)
        actions.addWidget(self.reject_button)
        layout.addLayout(actions)
        self.align_button = QPushButton("Onaylı kayıtları zaman eşleştir")
        self.align_button.clicked.connect(self.export_alignment)
        layout.addWidget(self.align_button)
        self.review_status = QLabel("Henüz inceleme raporu açılmadı.")
        self.review_status.setWordWrap(True)
        self.review_status.setObjectName("Muted")
        layout.addWidget(self.review_status)
        self._set_review_enabled(False)

    def _set_review_enabled(self, enabled: bool) -> None:
        for widget in (
            self.record_selector, self.reviewer, self.rationale,
            self.rights_verified, self.content_verified,
            self.approve_button, self.reject_button,
        ):
            widget.setEnabled(enabled)

    def _choose_report(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Video inceleme raporu aç", "",
            "ARIA review reports (*.json)"
        )
        if path:
            try:
                self.load_report(path)
            except (OSError, ValueError) as exc:
                self.review_status.setText(f"Rapor açılamadı: {exc}")

    def load_report(self, path: str | Path) -> None:
        report_path = Path(path)
        report = load_video_review_report(report_path)
        self.report_path = report_path
        self.report = report
        self.report_path_field.setText(str(report_path))
        self.record_selector.blockSignals(True)
        self.record_selector.clear()
        self._record_indices = []
        for index, item in enumerate(report["records"]):
            record = item.get("record", item)
            if record.get("decision") != "pending":
                continue
            self._record_indices.append(index)
            kind = record.get("source_type", "kayıt")
            start = record.get("start_ms")
            self.record_selector.addItem(f"{index + 1}. {kind} · {start} ms")
        self.record_selector.blockSignals(False)
        self._set_review_enabled(bool(self._record_indices))
        self._show_selected()
        if self._record_indices:
            self.review_status.setText(
                f"{len(self._record_indices)} bekleyen kayıt. Her kayıt ayrı incelenir."
            )
        else:
            self.review_status.setText("Bekleyen kayıt yok; inceleme tamamlanmış.")

    def _show_selected(self, *_args) -> None:
        selected = self.record_selector.currentIndex()
        if self.report is None or selected < 0 or selected >= len(self._record_indices):
            self.record_content.clear()
            return
        item = self.report["records"][self._record_indices[selected]]
        record = item.get("record", item)
        self.record_content.setPlainText(
            f"Tür: {record.get('source_type')}\n"
            f"Kaynak: {record.get('title')}\n"
            f"Zaman: {record.get('start_ms')}–{record.get('end_ms')} ms\n\n"
            f"{record.get('content', '')}"
        )

    def review_selected(self, decision: str) -> None:
        if self.report_path is None or self.report is None:
            self.review_status.setText("Önce bir rapor aç.")
            return
        selected = self.record_selector.currentIndex()
        if selected < 0 or selected >= len(self._record_indices):
            self.review_status.setText("İncelenecek bekleyen kayıt yok.")
            return
        if not self.reviewer.text().strip() or not self.rationale.text().strip():
            self.review_status.setText("İnceleyen kişi ve gerekçe zorunludur.")
            return
        try:
            updated = review_video_report_record(
                self.report_path,
                self._record_indices[selected],
                reviewer=self.reviewer.text(),
                decision=decision,
                rationale=self.rationale.text(),
                rights_verified=self.rights_verified.isChecked(),
                content_verified=self.content_verified.isChecked(),
            )
            self.load_report(self.report_path)
            self.review_status.setText(
                "Karar kaydedildi. Kalıcı model eğitimi başlatılmadı. "
                f"Rapor durumu: {updated['status']}."
            )
        except (OSError, ValueError) as exc:
            self.review_status.setText(f"Karar kaydedilemedi: {exc}")

    def export_alignment(self) -> None:
        if self.report_path is None:
            self.review_status.setText("Önce insan inceleme raporunu aç.")
            return
        output, _ = QFileDialog.getSaveFileName(
            self, "Zaman eşleştirme raporunu kaydet", "",
            "ARIA alignment reports (*.json)"
        )
        if not output:
            return
        try:
            artifact = export_approved_alignment(self.report_path, output)
            self.review_status.setText(
                f"{len(artifact['segments'])} zamanlı bölüm eşleştirildi. "
                "Öğrenme doğrulaması bekleniyor; model eğitimi yapılmadı."
            )
        except (OSError, ValueError) as exc:
            self.review_status.setText(f"Eşleştirme dışa aktarılamadı: {exc}")
