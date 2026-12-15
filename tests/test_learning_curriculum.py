import pytest

from aria.learning_curriculum import CurriculumError, load_curriculum, validate_curriculum


def sample():
    urls = [f"https://www.youtube.com/watch?v=python{i}" for i in range(4)]
    js_urls = [f"https://www.youtube.com/watch?v=javascript{i}" for i in range(4)]
    return {
        "learning_policy": {"languages_per_turn": 2, "videos_per_language_per_turn": 4},
        "curriculum_targets": {"programming_languages": 150, "tutorials_per_language": 4,
                              "target_verified_tutorial_urls": 600},
        "courses": [
            {"language": lang, "source_url": url, "source_metadata_verified": True,
             "content_ingestion_status": "queued_not_ingested", "learning_status": "not_started"}
            for lang, group in (("Python", urls), ("JavaScript", js_urls)) for url in group
        ],
        "learning_batches": [{"batch_id": "turn-001", "languages": [
            {"language": "Python", "video_urls": urls},
            {"language": "JavaScript", "video_urls": js_urls},
        ]}],
    }


def test_two_language_eight_video_batch_is_valid():
    data = sample()
    validate_curriculum(data)
    assert data["_validation_summary"]["learning_batches"] == 1
    assert data["_validation_summary"]["target_reached"] is False


def test_partial_curriculum_is_not_complete():
    data = sample()
    validate_curriculum(data)
    assert data["_validation_summary"]["registered_courses"] == 8
    assert data["_validation_summary"]["target_verified_tutorial_urls"] == 600


def test_target_arithmetic_must_match():
    data = sample()
    data["curriculum_targets"]["target_verified_tutorial_urls"] = 599
    with pytest.raises(CurriculumError, match="languages"):
        validate_curriculum(data)


def test_duplicate_course_urls_are_rejected():
    data = sample()
    data["courses"].append(dict(data["courses"][0]))
    with pytest.raises(CurriculumError, match="Duplicate"):
        validate_curriculum(data)


def test_non_youtube_url_is_rejected():
    data = sample()
    data["courses"][0]["source_url"] = "http://example.com/video"
    with pytest.raises(CurriculumError, match="YouTube"):
        validate_curriculum(data)


def test_unverified_source_cannot_be_completed():
    data = sample()
    data["courses"][0]["source_metadata_verified"] = False
    data["courses"][0]["learning_status"] = "completed"
    with pytest.raises(CurriculumError, match="completed"):
        validate_curriculum(data)


def test_ingestion_requires_verified_source():
    data = sample()
    data["courses"][0]["source_metadata_verified"] = False
    data["courses"][0]["content_ingestion_status"] = "ingested"
    with pytest.raises(CurriculumError, match="verified"):
        validate_curriculum(data)


def test_batch_requires_exactly_two_languages():
    data = sample()
    data["learning_batches"][0]["languages"].pop()
    with pytest.raises(CurriculumError, match="exactly 2"):
        validate_curriculum(data)


def test_batch_requires_four_distinct_videos_per_language():
    data = sample()
    data["learning_batches"][0]["languages"][0]["video_urls"].pop()
    with pytest.raises(CurriculumError, match="exactly 4"):
        validate_curriculum(data)


def test_batch_urls_must_be_registered():
    data = sample()
    data["learning_batches"][0]["languages"][0]["video_urls"][0] = (
        "https://www.youtube.com/watch?v=notregistered"
    )
    with pytest.raises(CurriculumError, match="registered"):
        validate_curriculum(data)


def test_load_real_curriculum():
    data = load_curriculum("docs/learning/video_curriculum.json")
    assert data["_validation_summary"]["learning_batches"] >= 1


def test_malformed_json_is_reported(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(CurriculumError, match="valid UTF-8 JSON"):
        load_curriculum(path)


def test_batch_rejects_unverified_registered_course():
    data = sample()
    data["courses"][0]["source_metadata_verified"] = False
    with pytest.raises(CurriculumError, match="verified source metadata"):
        validate_curriculum(data)


def test_batch_rejects_language_mismatch():
    data = sample()
    data["courses"][0]["language"] = "JavaScript"
    with pytest.raises(CurriculumError, match="language must match"):
        validate_curriculum(data)
