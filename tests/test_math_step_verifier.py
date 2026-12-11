import json

from training.verify_math_steps import _evaluate, inspect_steps


def test_evaluate_turkish_number_formats_and_operators():
    assert _evaluate("12000-3000") == 9000
    assert _evaluate("0.30*120") == 36
    assert _evaluate("30/120") == 0.25
    assert _evaluate("12+(14*5)") == 82


def test_detects_wrong_arithmetic_equality(tmp_path):
    source = tmp_path / "sample.jsonl"
    rows = [
        {"problem": "2+2?", "solution": "2 + 2 = 4.", "answer": 4},
        {"problem": "3+3?", "solution": "3 + 3 = 7.", "answer": 7},
    ]
    source.write_text("\n".join(json.dumps(x) for x in rows) + "\n", encoding="utf-8")
    report = inspect_steps(source)
    assert report["arithmetic_equalities_checked"] == 2
    assert report["arithmetic_equalities_matched"] == 1
    assert len(report["arithmetic_equalities_mismatched"]) == 1
    assert report["training_approval"] is False


def test_does_not_claim_full_correctness(tmp_path):
    source = tmp_path / "sample.jsonl"
    row = {"problem": "What is 2+2?", "solution": "2 + 2 = 4.", "answer": 5}
    source.write_text(json.dumps(row) + "\n", encoding="utf-8")
    report = inspect_steps(source)
    assert report["human_math_review_required"] is True
    assert report["training_approval"] is False


def test_clock_times_are_not_treated_as_arithmetic_equalities(tmp_path):
    source = tmp_path / "clock.jsonl"
    row = {"problem": "How many minutes?", "solution": "09:15 - 08:00 = 75 dakika.", "answer": 75}
    source.write_text(json.dumps(row) + "\\n", encoding="utf-8")
    report = inspect_steps(source)
    assert report["arithmetic_equalities_mismatched"] == []
    assert report["training_approval"] is False
