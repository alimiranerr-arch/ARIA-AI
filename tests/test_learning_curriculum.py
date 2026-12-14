import pytest

from aria.learning_curriculum import CurriculumError, load_curriculum, validate_curriculum


def sample():
    return {
        "learning_policy": {
            "languages_per_turn": 2,
            "videos_per_language_per_turn": 4,
        },
        "curriculum_targets": {
            "programming_languages": 150,
            "tutorials_per_language": 4,
            "target_verified_tutorial_urls": 600,
        },
        "courses": [{
            "language": "Python",
            "source_url": "https://www.youtube.com/watch?v=python1",
            "source_metadata_verified": True,
            "content_ingestion_status": "queued_not_ingested",
            "learning_status": "not_started",
        }],
        "learning_batches": [],
    }


def test_partial_curriculum_is_valid_but_not_complete():
    data = sample()
    validate_curriculum(data)
    assert data["_validation_summary"]["registered_courses"] == 1
    assert data["_validation_summary"]["target_reached"] is False


def test_target_arithmetic_must_match():
    data = sample()
    data["curriculum_targets"]["target_verified_tutorial_urls"] = 599
    with pytest.raises(CurriculumError, match="languages"):
        validate_curriculum(data)


def test_duplicate_urls_are_rejected():
    data = sample()
    duplicate = dict(data["courses"][0])
    data["courses"].append(duplicate)
    with pytest.raises(CurriculumError, match="Duplicate"):
        validate_curriculum(data)


def test_non_youtube_or_insecure_url_is_rejected():
    data = sample()
    data["courses"][0]["source_url"] = "http://example.com/video"
    with pytest.raises(CurriculumError, match="YouTube"):
        validate_curriculum(data)


def test_unverified_source_cannot_be_marked_completed():
    data = sample()
    data["courses"][0]["source_metadata_verified"] = False
    data["courses"][0]["learning_status"] = "completed"
    with pytest.raises(CurriculumError, match="completed"):
        validate_curriculum(data)


def test_ingestion_requires_verified_source_metadata():
    data = sample()
    data["courses"][0]["source_metadata_verified"] = False
    data["courses"][0]["content_ingestion_status"] = "ingested"
    with pytest.raises(CurriculumError, match="verified"):
        validate_curriculum(data)


def test_each_batch_requires_two_languages_and_four_videos_each():
    data = sample()
    data["learning_batches"] = [{
        "batch_id": "turn-001",
        "languages": [
            {"language": "Python", "video_urls": ["https://www.youtube.com/watch?v=python1"] * 4},
            {"language": "JavaScript", "video_urls": ["https://www.youtube.com/watch?v=python1"] * 4},
        ],
    }]
    with pytest.raises(CurriculumError, match="exactly 4"):
        validate_curriculum(data)


def test_batch_must_have_exactly_two_distinct_languages():
    data = sample()
    data["learning_batches"] = [{"batch_id": "turn-001", "languages": [
        {"language": "Python", "video_urls": []},
    ]}]
    with pytest.raises(CurriculumError, match="exactly 2"):
        validate_curriculum(data)


def test_load_real_curriculum():
    data = load_curriculum("docs/learning/video_curriculum.json")
    assert data["_validation_summary"]["registered_courses"] >= 1
    assert data["_validation_summary"]["target_verified_tutorial_urls"] == 600


def test_malformed_json_is_reported(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(CurriculumError, match="valid UTF-8 JSON"):
        load_curriculum(path)
