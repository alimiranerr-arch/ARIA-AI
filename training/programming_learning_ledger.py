"""Evidence-based progress ledger for ARIA's programming video curriculum."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

VIDEO_STATUSES = {"not_started", "reviewed"}
TRANSCRIPT_STATUSES = {"missing", "available"}
ANALYSIS_STATUSES = {"not_run", "completed"}

def build_learning_stage(catalog: dict[str, Any], languages: list[str] | tuple[str, str],
                         stage_number: int = 1, videos_per_language: int = 4) -> dict[str, Any]:
    """Create one stage for exactly two distinct languages, without inventing URLs."""
    if len(languages) != 2 or len({name.strip().casefold() for name in languages}) != 2:
        raise ValueError("A stage must contain exactly two distinct languages")
    if stage_number < 1 or videos_per_language < 1:
        raise ValueError("stage_number and videos_per_language must be positive")
    sources = catalog.get("sources", [])
    stage = {"schema_version": 1, "stage_number": stage_number,
             "videos_per_language": videos_per_language, "learning_claim": "none",
             "languages": {}}
    for language in languages:
        matches = [item for item in sources
                   if str(item.get("language", "")).casefold() == language.casefold()
                   and str(item.get("url", "")).startswith("https://")]
        videos = []
        for index in range(videos_per_language):
            source = matches[index] if index < len(matches) else None
            videos.append({"video_number": index + 1,
                           "source_url": source["url"] if source else None,
                           "viewing_status": "not_started",
                           "transcript_status": "missing",
                           "analysis_status": "not_run",
                           "understanding_score": None, "evidence_ids": []})
        stage["languages"][language] = {
            "videos": videos,
            "professional_assessment": {"status": "not_tested", "score": None, "evidence_ids": []},
            "proficiency_status": "not_started"}
    return stage

def record_video_review(stage: dict[str, Any], language: str, video_number: int, *,
                        source_url: str | None = None, viewing_status: str | None = None,
                        transcript_status: str | None = None, analysis_status: str | None = None,
                        understanding_score: int | None = None,
                        evidence_ids: list[str] | None = None) -> dict[str, Any]:
    """Update one video record; reviewed/understood claims require traceable evidence."""
    try:
        if video_number < 1:
            raise ValueError("video_number must be positive")
        record = stage["languages"][language]["videos"][video_number - 1]
    except (KeyError, IndexError, TypeError):
        raise ValueError("Unknown language or video number") from None
    if source_url is not None:
        if not source_url.startswith("https://"):
            raise ValueError("source_url must use HTTPS")
        record["source_url"] = source_url
    if viewing_status is not None:
        if viewing_status not in VIDEO_STATUSES:
            raise ValueError("Invalid viewing_status")
        if viewing_status == "reviewed" and not record.get("source_url"):
            raise ValueError("A reviewed video must have a source URL")
        record["viewing_status"] = viewing_status
    if transcript_status is not None:
        if transcript_status not in TRANSCRIPT_STATUSES:
            raise ValueError("Invalid transcript_status")
        record["transcript_status"] = transcript_status
    if analysis_status is not None:
        if analysis_status not in ANALYSIS_STATUSES:
            raise ValueError("Invalid analysis_status")
        if analysis_status == "completed" and record["transcript_status"] != "available":
            raise ValueError("Analysis cannot complete without an available transcript")
        record["analysis_status"] = analysis_status
    if understanding_score is not None:
        if not 0 <= understanding_score <= 100:
            raise ValueError("understanding_score must be between 0 and 100")
        if analysis_status != "completed" and record["analysis_status"] != "completed":
            raise ValueError("Understanding score requires completed analysis")
        record["understanding_score"] = understanding_score
    if evidence_ids is not None:
        if any(not isinstance(item, str) or not item.strip() for item in evidence_ids):
            raise ValueError("evidence_ids must contain non-empty strings")
        record["evidence_ids"] = list(dict.fromkeys(evidence_ids))

    # A status label alone is not evidence. Keep the ledger from recording a
    # reviewed/understood item unless its transcript, analysis and evidence are
    # all present in the same record.
    if record["viewing_status"] == "reviewed" and not (
        record["transcript_status"] == "available"
        and record["analysis_status"] == "completed"
        and record["evidence_ids"]
    ):
        raise ValueError("A reviewed video requires a transcript, completed analysis, and evidence IDs")
    if record["understanding_score"] is not None and not record["evidence_ids"]:
        raise ValueError("An understanding score requires evidence IDs")
    _refresh_proficiency(stage, language)
    return stage

def record_professional_assessment(stage: dict[str, Any], language: str, score: int,
                                   evidence_ids: list[str]) -> dict[str, Any]:
    """Record an independently evidenced assessment; 100 is required for professional_100."""
    if not 0 <= score <= 100:
        raise ValueError("score must be between 0 and 100")
    if not evidence_ids or any(not isinstance(item, str) or not item.strip() for item in evidence_ids):
        raise ValueError("Assessment requires non-empty evidence_ids")
    try:
        entry = stage["languages"][language]
    except KeyError:
        raise ValueError("Unknown language") from None
    entry["professional_assessment"] = {
        "status": "passed" if score == 100 else "needs_improvement",
        "score": score, "evidence_ids": list(dict.fromkeys(evidence_ids))}
    _refresh_proficiency(stage, language)
    return stage

def _refresh_proficiency(stage: dict[str, Any], language: str) -> None:
    entry = stage["languages"][language]
    complete = all(v["viewing_status"] == "reviewed"
                    and v["transcript_status"] == "available"
                    and v["analysis_status"] == "completed"
                    and v["understanding_score"] is not None and bool(v["evidence_ids"])
                    for v in entry["videos"])
    assessment = entry["professional_assessment"]
    if complete and assessment["score"] == 100 and assessment["evidence_ids"]:
        entry["proficiency_status"] = "professional_100"
    elif any(v["viewing_status"] != "not_started" for v in entry["videos"]):
        entry["proficiency_status"] = "in_progress"
    else:
        entry["proficiency_status"] = "not_started"

def load_source_catalog(path: str | Path) -> dict[str, Any]:
    """Load the user-maintained source catalog from JSON."""
    with Path(path).open("r", encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data, dict) or not isinstance(data.get("sources"), list):
        raise ValueError("Invalid programming video source catalog")
    return data
