import json
from pathlib import Path

import pytest

from training.video_source_catalog import (
    VideoSourceCatalog,
    VideoSourceCatalogError,
    canonicalize_youtube_url,
)


def test_canonicalizes_supplied_short_url_without_network_access():
    url, video_id = canonicalize_youtube_url("https://youtu.be/z-Xl9tGqH14?si=tracking")
    assert url == "https://www.youtube.com/watch?v=z-Xl9tGqH14"
    assert video_id == "z-Xl9tGqH14"


@pytest.mark.parametrize("url", [
    "http://www.youtube.com/watch?v=z-Xl9tGqH14",
    "https://youtube.com.evil.example/watch?v=z-Xl9tGqH14",
    "https://youtube.com/playlist?list=abc",
    "https://youtube.com/watch?v=short",
    "https://user:pass@youtube.com/watch?v=z-Xl9tGqH14",
])
def test_rejects_unsafe_or_non_video_urls(url):
    with pytest.raises(VideoSourceCatalogError):
        canonicalize_youtube_url(url)


def test_adds_and_deduplicates_source_with_training_disabled(tmp_path):
    catalog = VideoSourceCatalog(tmp_path)
    first = catalog.add_youtube_source(
        "https://youtu.be/z-Xl9tGqH14?si=tracking",
        domain="blender",
        title="Beginner Blender Tutorial (2026)",
    )
    second = catalog.add_youtube_source(
        "https://www.youtube.com/watch?v=z-Xl9tGqH14",
        domain="blender",
    )
    assert first["status"] == "added"
    assert second["status"] == "already_exists"
    source = catalog.list_sources()["sources"][0]
    assert source["ingestion_status"] == "not_ingested"
    assert source["content_analysis_status"] == "not_analyzed"
    assert source["approved_for_training"] is False
    assert source["model_weights_updated"] is False
    assert source["title"] == "Beginner Blender Tutorial (2026)"


def test_rejects_symlinked_catalog_path(tmp_path):
    outside = tmp_path.parent / "outside-video-catalog.json"
    outside.write_text(json.dumps({"schema_version": 1, "sources": []}), encoding="utf-8")
    link = tmp_path / "training"
    link.symlink_to(outside.parent, target_is_directory=True)
    with pytest.raises(VideoSourceCatalogError):
        VideoSourceCatalog(tmp_path)


def test_catalog_list_bounds_limit(tmp_path):
    catalog = VideoSourceCatalog(tmp_path)
    with pytest.raises(VideoSourceCatalogError):
        catalog.list_sources(limit=0)
