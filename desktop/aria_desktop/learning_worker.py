"""Background worker for the desktop's local-model lesson sessions."""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from aria.lesson_runtime import LessonSession, OllamaLessonLearner
from aria.learning_memory import LearningMemoryStore


class LearningWorker(QThread):
    completed = Signal(str)
    failed = Signal(str)

    def __init__(self, *, model_name: str, endpoint: str, pack_path: Path,
                 report_path: Path, parent=None) -> None:
        super().__init__(parent)
        self.model_name = model_name
        self.endpoint = endpoint
        self.pack_path = pack_path
        self.report_path = report_path

    def run(self) -> None:
        try:
            learner = OllamaLessonLearner(self.model_name, endpoint=self.endpoint)
            memory = LearningMemoryStore(self.report_path.parent / "learning-memory.json")
            session = LessonSession(learner, memory_store=memory)
            results = session.run_pack(self.pack_path, model_name=self.model_name)
            report = {
                "schema_version": 1,
                "assessment_type": "in_context_comprehension_not_weight_training",
                "model_name": self.model_name,
                "lessons": [item.to_dict() for item in results],
                "all_lessons_passed": all(item.passed for item in results),
            }
            self.report_path.parent.mkdir(parents=True, exist_ok=True)
            self.report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            lines = [
                f"{item.language}: {item.score_percent}% — "
                f"{'BAŞARILI' if item.passed else 'TEKRAR GEREKLİ'}"
                for item in results
            ]
            lines.append(f"Rapor: {self.report_path}")
            self.completed.emit("\n".join(lines))
        except Exception as exc:
            # Keep provider/network details out of the UI; the user can inspect
            # local Ollama logs for diagnosis.
            self.failed.emit(f"Öğrenme oturumu tamamlanamadı: {type(exc).__name__}: {exc}")
