import json

from training.inspect_math_dataset import inspect_jsonl, normalize_question


def test_normalize_question_ignores_case_and_repeated_whitespace():
    assert normalize_question("  Kaç   eder? ") == "kaç eder?"


def test_inspect_jsonl_reports_structure_and_duplicates(tmp_path):
    source = tmp_path / "math.jsonl"
    rows = [
        {"problem": "2 + 2 kaç eder?", "solution": "2+2=4", "answer": 4},
        {"problem": "  2 + 2 KAÇ EDER? ", "solution": "Aynı soru", "answer": "4"},
        {"problem": "Eksik alan", "solution": "Çözüm"},
        {"problem": "", "solution": "Çözüm", "answer": 0},
    ]
    source.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
        + "\n{bozuk json}\n",
        encoding="utf-8",
    )

    report = inspect_jsonl(source)

    assert report["records"] == 5
    assert report["structurally_valid"] == 2
    assert report["malformed_json_or_non_object"] == 1
    assert report["missing_required_fields"] == 1
    assert report["blank_or_invalid_required_fields"] == 1
    assert report["duplicate_questions_after_whitespace_and_case_normalization"] == 1
    assert report["unique_questions"] == 1
    assert report["training_approval"] is False
