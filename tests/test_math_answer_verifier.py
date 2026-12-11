import json

from training.verify_math_answers import inspect_answers, parse_turkish_number


def test_parse_turkish_numbers():
    assert parse_turkish_number("5 250") == 5250
    assert parse_turkish_number("12.000") == 12000
    assert parse_turkish_number("0,25") == 0.25


def test_final_numeric_mention_check_is_explicitly_heuristic(tmp_path):
    source = tmp_path / "sample.jsonl"
    rows = [
        {"problem": "2+2?", "solution": "İşlem: 2 + 2 = 4.", "answer": 4},
        {"problem": "3+3?", "solution": "İşlem: 3 + 3 = 6.", "answer": 7},
    ]
    source.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n", encoding="utf-8")
    report = inspect_answers(source)
    assert report["records_checked"] == 2
    assert report["last_numeric_mention_matches_answer"] == 1
    assert len(report["last_numeric_mention_mismatches"]) == 1
    assert report["human_math_review_required"] is True
    assert report["training_approval"] is False
