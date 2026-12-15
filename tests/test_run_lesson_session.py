import json

from training import run_lesson_session


class FakeLearner:
    def __init__(self, model, endpoint):
        self.model = model

    def answer_lesson(self, lesson):
        return {"pyf-q1": "def", "pyf-q2": "dict", "pyf-q3": "return",
                "pyf-q4": "except", "pyf-q5": "__name__"} if lesson["language"] == "Python" else {
            "jsf-q1": "const", "jsf-q2": "===", "jsf-q3": "promise",
            "jsf-q4": "find", "jsf-q5": "await"
        }


def test_cli_writes_explicit_assessment_report(tmp_path, monkeypatch):
    monkeypatch.setattr(run_lesson_session, "OllamaLessonLearner", FakeLearner)
    report = tmp_path / "report.json"
    code = run_lesson_session.main([
        "--model", "fake-model",
        "--pack", "docs/learning/foundations_stage_001.json",
        "--report", str(report),
    ])
    data = json.loads(report.read_text(encoding="utf-8"))
    assert code == 0
    assert data["assessment_type"] == "in_context_comprehension_not_weight_training"
    assert data["all_lessons_passed"] is True
    assert {item["language"] for item in data["lessons"]} == {"Python", "JavaScript"}
