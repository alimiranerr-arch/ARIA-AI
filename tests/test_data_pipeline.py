import json

import pytest

from training.prepare_data import (
    load_approved_documents,
    split_documents,
    summarize_duplicates,
    summarize_dataset,
)


def approved_record(text="Merhaba ARIA", language="tr"):
    return {
        "text": text,
        "language": language,
        "source": "author-created",
        "source_url": "https://example.org/original-work",
        "dataset_version": "v1.0",
        "license": "CC0",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "attribution": "Original text by the test author",
        "training_permission_basis": "Original text created by the author; CC0 dedication confirmed.",
        "upstream_sources_reviewed": True,
        "reviewed_by": "adult-reviewer",
        "review_date": "2026-12-08",
        "decision": "approved",
        "approved_for_training": True,
    }


def write_records(path, records):
    path.write_text(
        "\n".join(json.dumps(record) for record in records), encoding="utf-8"
    )


def test_dataset_loader_deduplicates_identical_documents(tmp_path):
    source = tmp_path / "records.jsonl"
    first = approved_record()
    second = approved_record()
    second["source"] = "duplicate-copy"
    write_records(source, [first, second])
    documents = load_approved_documents(source)
    assert len(documents) == 1
    assert documents[0]["source_url"] == first["source_url"]


def test_dataset_loader_rejects_unreviewed_records(tmp_path):
    source = tmp_path / "records.jsonl"
    record = approved_record("Hello ARIA")
    record["approved_for_training"] = False
    write_records(source, [record])
    with pytest.raises(ValueError, match="approved_for_training=true"):
        load_approved_documents(source)


def test_dataset_loader_rejects_missing_provenance(tmp_path):
    source = tmp_path / "records.jsonl"
    record = approved_record("Hello ARIA")
    del record["source_url"]
    write_records(source, [record])
    with pytest.raises(ValueError, match="source_url is required"):
        load_approved_documents(source)


def test_dataset_loader_rejects_unapproved_decision(tmp_path):
    source = tmp_path / "records.jsonl"
    record = approved_record("Hello ARIA")
    record["decision"] = "needs_clarification"
    write_records(source, [record])
    with pytest.raises(ValueError, match="decision must be exactly 'approved'"):
        load_approved_documents(source)


@pytest.mark.parametrize("field,value,error", [
    ("source_url", "http://example.org/source", "valid HTTPS URL"),
    ("license_url", "not-a-url", "valid HTTPS URL"),
    ("review_date", "08/12/2026", "YYYY-MM-DD"),
    ("review_date", "20261208", "YYYY-MM-DD"),
    ("dataset_version", "not pinned", "fixed version"),
    ("language", "de", "language must be tr, en, or mixed"),
])
def test_dataset_loader_rejects_invalid_review_metadata(tmp_path, field, value, error):
    source = tmp_path / "records.jsonl"
    record = approved_record("Metadata validation test")
    record[field] = value
    write_records(source, [record])
    with pytest.raises(ValueError, match=error):
        load_approved_documents(source)


def test_dataset_quality_summary_counts_languages_and_text_size():
    documents = [
        {"text": "Merhaba ARIA", "language": "tr"},
        {"text": "Hello ARIA!", "language": "en"},
        {"text": "Merhaba hello", "language": "mixed"},
    ]
    summary = summarize_dataset(documents)
    assert summary["document_count"] == 3
    assert summary["character_count"] == 36
    assert summary["word_count"] == 6
    assert summary["language_document_counts"] == {"en": 1, "mixed": 1, "tr": 1}
    assert summary["language_breakdown"]["tr"] == {
        "documents": 1, "characters": 12, "words": 2, "document_percent": 33.33,
        "character_percent": 33.33, "word_percent": 33.33
    }
    assert summary["language_breakdown"]["en"]["document_percent"] == 33.33
    assert summary["language_breakdown"]["en"]["character_percent"] == 30.56
    assert summary["language_breakdown"]["mixed"]["words"] == 2
    assert summary["language_breakdown"]["mixed"]["word_percent"] == 33.33
    assert abs(sum(item["character_percent"] for item in summary["language_breakdown"].values()) - 100.0) <= 0.02
    assert abs(sum(item["word_percent"] for item in summary["language_breakdown"].values()) - 100.0) <= 0.02


def test_dataset_split_is_reproducible_and_non_empty():
    documents = [
        {"text": f"Document {index}", "source": "test", "license": "CC0"}
        for index in range(3)
    ]
    first = split_documents(documents, seed=7)
    second = split_documents(documents, seed=7)
    assert first == second
    assert all(first[name] for name in ("train", "validation", "test"))
    assert sum(len(items) for items in first.values()) == 3



def test_dataset_quality_summary_handles_documents_without_words():
    documents = [
        {"text": "!!!", "language": "tr"},
        {"text": "...", "language": "en"},
        {"text": "—", "language": "mixed"},
    ]
    summary = summarize_dataset(documents)
    assert summary["word_count"] == 0
    assert all(
        stats["word_percent"] == 0.0
        for stats in summary["language_breakdown"].values()
    )



def test_duplicate_summary_reports_exact_text_duplicates(tmp_path):
    source = tmp_path / "records.jsonl"
    first = approved_record("  Merhaba ARIA  ")
    duplicate = approved_record("Merhaba ARIA")
    third = approved_record("Hello ARIA", language="en")
    write_records(source, [first, duplicate, third])

    summary = summarize_duplicates(source)

    assert summary["input_record_count"] == 3
    assert summary["unique_text_count"] == 2
    assert summary["duplicate_record_count"] == 1
    assert summary["duplicate_percent"] == 33.33
    assert summary["method"] == "exact text match after trimming outer whitespace"


def test_duplicate_summary_handles_empty_input(tmp_path):
    source = tmp_path / "empty.jsonl"
    source.write_text("", encoding="utf-8")

    summary = summarize_duplicates(source)

    assert summary["input_record_count"] == 0
    assert summary["duplicate_record_count"] == 0
    assert summary["duplicate_percent"] == 0.0



def test_dataset_quality_summary_flags_short_documents_without_rejecting_them():
    documents = [
        {"text": "Short", "language": "tr"},
        {"text": "This document is long enough.", "language": "en"},
    ]

    summary = summarize_dataset(documents)

    assert summary["short_document_threshold_characters"] == 20
    assert summary["short_document_count"] == 1
    assert summary["document_count"] == 2



def test_dataset_loader_rejects_missing_training_permission_basis(tmp_path):
    source = tmp_path / "records.jsonl"
    record = approved_record("Permission basis test")
    del record["training_permission_basis"]
    write_records(source, [record])

    with pytest.raises(ValueError, match="training_permission_basis is required"):
        load_approved_documents(source)


def test_dataset_loader_rejects_unreviewed_upstream_sources(tmp_path):
    source = tmp_path / "records.jsonl"
    record = approved_record("Upstream review test")
    record["upstream_sources_reviewed"] = False
    write_records(source, [record])

    with pytest.raises(ValueError, match="upstream_sources_reviewed must be true"):
        load_approved_documents(source)
