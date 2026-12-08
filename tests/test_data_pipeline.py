import json

import pytest

from training.prepare_data import load_approved_documents, split_documents


def test_dataset_loader_deduplicates_identical_documents(tmp_path):
    source = tmp_path / "records.jsonl"
    records = [
        {
            "text": "Merhaba ARIA",
            "source": "author-created",
            "license": "CC0",
            "approved_for_training": True,
        },
        {
            "text": "Merhaba ARIA",
            "source": "author-created-copy",
            "license": "CC0",
            "approved_for_training": True,
        },
    ]
    source.write_text(
        "\n".join(json.dumps(record) for record in records), encoding="utf-8"
    )

    documents = load_approved_documents(source)
    assert len(documents) == 1


def test_dataset_loader_rejects_unreviewed_records(tmp_path):
    source = tmp_path / "records.jsonl"
    record = {
        "text": "Hello ARIA",
        "source": "author-created",
        "license": "CC0",
        "approved_for_training": False,
    }
    source.write_text(json.dumps(record), encoding="utf-8")

    with pytest.raises(ValueError, match="approved_for_training=true"):
        load_approved_documents(source)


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
