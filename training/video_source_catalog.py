"""Workspace-scoped catalog for ARIA video sources.

Cataloguing a URL never downloads media, fetches captions, analyzes content,
or grants training permission. Only explicitly authorized local media/captions
may proceed through their separate intake and review workflows.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse


MAX_CATALOG_BYTES = 1_048_576
MAX_SOURCES = 2_000
YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
ALLOWED_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be"}


class VideoSourceCatalogError(ValueError):
    """Raised when a source catalog operation is invalid or unsafe."""


def canonicalize_youtube_url(raw_url: str) -> tuple[str, str]:
    """Return a canonical watch URL and video ID; never perform network access."""
    if not isinstance(raw_url, str) or len(raw_url) > 2048:
        raise VideoSourceCatalogError("A YouTube HTTPS URL is required")
    parsed = urlparse(raw_url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in ALLOWED_YOUTUBE_HOSTS:
        raise VideoSourceCatalogError("Only HTTPS YouTube video URLs are accepted")
    if parsed.username or parsed.password or parsed.port not in (None, 443):
        raise VideoSourceCatalogError("Credentials and custom ports are not allowed")
    if host.endswith("youtu.be"):
        video_id = parsed.path.strip("/").split("/")[0]
    else:
        if parsed.path != "/watch":
            raise VideoSourceCatalogError("Only individual YouTube watch URLs are accepted")
        video_id = parse_qs(parsed.query).get("v", [""])[0]
    if not YOUTUBE_ID.fullmatch(video_id):
        raise VideoSourceCatalogError("The URL does not contain a valid YouTube video ID")
    return f"https://www.youtube.com/watch?v={video_id}", video_id


class VideoSourceCatalog:
    """Small atomic JSON catalog stored inside one configured workspace."""

    def __init__(self, workspace: str | os.PathLike[str], relative_path: str = "training/video_source_manifest.json") -> None:
        root = Path(workspace).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError("Catalog workspace must be a directory")
        candidate = Path(relative_path)
        if candidate.is_absolute() or any(part in {"..", ""} for part in candidate.parts):
            raise VideoSourceCatalogError("Catalog path must be workspace-relative")
        cursor = root
        for part in candidate.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise VideoSourceCatalogError("Symbolic links are not allowed in catalog paths")
        resolved = (root / candidate).resolve(strict=False)
        try:
            resolved.relative_to(root)
        except ValueError as exc:
            raise VideoSourceCatalogError("Catalog path escapes the workspace") from exc
        self.root = root
        self.path = resolved
        self.relative_path = candidate.as_posix()

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"schema_version": 1, "purpose": "ARIA Agent Mode video-source catalog.", "sources": []}
        if self.path.is_symlink() or not self.path.is_file():
            raise VideoSourceCatalogError("Catalog must be a regular, non-symlink file")
        if self.path.stat().st_size > MAX_CATALOG_BYTES:
            raise VideoSourceCatalogError("Catalog exceeds the configured size limit")
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise VideoSourceCatalogError("Catalog JSON is invalid") from exc
        if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("sources"), list):
            raise VideoSourceCatalogError("Catalog schema is invalid")
        if len(data["sources"]) > MAX_SOURCES:
            raise VideoSourceCatalogError("Catalog contains too many sources")
        return data

    def list_sources(self, *, domain: str | None = None, limit: int = 100) -> dict[str, Any]:
        if type(limit) is not int or not 1 <= limit <= 500:
            raise VideoSourceCatalogError("limit must be between 1 and 500")
        if domain is not None and (not isinstance(domain, str) or len(domain) > 80):
            raise VideoSourceCatalogError("domain filter is invalid")
        data = self._read()
        items = data["sources"]
        if domain:
            items = [item for item in items if isinstance(item, dict) and item.get("domain") == domain]
        return {"count": len(items), "sources": items[:limit], "truncated": len(items) > limit}

    def add_youtube_source(
        self, url: str, *, domain: str, title: str = "", supplied_by_user: bool = True,
        curriculum_track_id: str | None = None, curriculum_slot: int | None = None,
    ) -> dict[str, Any]:
        canonical_url, video_id = canonicalize_youtube_url(url)
        if not isinstance(domain, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{1,39}", domain):
            raise VideoSourceCatalogError("domain must be a short lowercase identifier")
        if not isinstance(title, str) or len(title) > 240:
            raise VideoSourceCatalogError("title must be a string of at most 240 characters")
        if type(supplied_by_user) is not bool:
            raise VideoSourceCatalogError("supplied_by_user must be boolean")
        if (curriculum_track_id is None) != (curriculum_slot is None):
            raise VideoSourceCatalogError("curriculum_track_id and curriculum_slot must be supplied together")
        if curriculum_track_id is not None:
            if domain != "programming" or not isinstance(curriculum_track_id, str) or not re.fullmatch(r"lang-\d{3}", curriculum_track_id):
                raise VideoSourceCatalogError("A programming curriculum track ID is required")
            if type(curriculum_slot) is not int or not 1 <= curriculum_slot <= 4:
                raise VideoSourceCatalogError("curriculum_slot must be between 1 and 4")
            curriculum_path = self.root / "training" / "programming_language_curriculum.json"
            for candidate in (self.root / "training", curriculum_path):
                if candidate.is_symlink():
                    raise VideoSourceCatalogError("Curriculum path cannot contain symbolic links")
            try:
                curriculum_path.resolve(strict=True).relative_to(self.root)
                curriculum = json.loads(curriculum_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError, ValueError) as exc:
                raise VideoSourceCatalogError("Programming curriculum could not be read safely") from exc
            tracks = curriculum.get("languages") if isinstance(curriculum, dict) else None
            if not isinstance(tracks, list) or not any(
                isinstance(track, dict) and track.get("id") == curriculum_track_id
                for track in tracks
            ):
                raise VideoSourceCatalogError("Unknown programming curriculum track ID")

        data = self._read()
        for existing in data["sources"]:
            if isinstance(existing, dict) and existing.get("url") == canonical_url:
                return {"status": "already_exists", "source": existing}
        if curriculum_track_id is not None and any(
            isinstance(existing, dict)
            and existing.get("curriculum_track_id") == curriculum_track_id
            and existing.get("curriculum_slot") == curriculum_slot
            for existing in data["sources"]
        ):
            raise VideoSourceCatalogError("This curriculum video slot already has a catalogued source")
        if len(data["sources"]) >= MAX_SOURCES:
            raise VideoSourceCatalogError("Catalog source limit reached")
        source = {
            "source_id": f"youtube-{video_id}",
            "source_type": "youtube_video",
            "domain": domain,
            "curriculum_track_id": curriculum_track_id,
            "curriculum_slot": curriculum_slot,
            "url": canonical_url,
            "title": title.strip(),
            "supplied_by_user": supplied_by_user,
            "rights_status": "unknown",
            "review_status": "pending",
            "ingestion_status": "not_ingested",
            "content_analysis_status": "not_analyzed",
            "source_media_retained": False,
            "approved_for_training": False,
            "model_weights_updated": False,
            "catalogued_at": datetime.now(timezone.utc).isoformat(),
        }
        data["sources"].append(source)
        self._write(data)
        return {"status": "added", "source": source}

    def review_curriculum_source(
        self,
        source_id: str,
        *,
        confirmed_source_id: str,
        decision: str,
        language_match: bool,
        ratings: dict[str, int],
        reviewer_note: str = "",
    ) -> dict[str, Any]:
        """Record a human quality review; never infer content or grant media rights."""
        if not isinstance(source_id, str) or not re.fullmatch(r"youtube-[A-Za-z0-9_-]{11}", source_id):
            raise VideoSourceCatalogError("A valid catalog source_id is required")
        if confirmed_source_id != source_id:
            raise VideoSourceCatalogError("Explicit source ID confirmation is required")
        if decision not in {"accepted", "rejected", "needs_correction"}:
            raise VideoSourceCatalogError("decision must be accepted, rejected, or needs_correction")
        if type(language_match) is not bool:
            raise VideoSourceCatalogError("language_match must be boolean")
        required_ratings = {
            "topic_relevance", "level_fit", "coverage_completeness",
            "teaching_clarity", "practical_examples",
        }
        if not isinstance(ratings, dict) or set(ratings) != required_ratings:
            raise VideoSourceCatalogError("All five quality ratings are required")
        if any(type(value) is not int or not 1 <= value <= 5 for value in ratings.values()):
            raise VideoSourceCatalogError("Quality ratings must be integers from 1 to 5")
        if not isinstance(reviewer_note, str) or len(reviewer_note) > 1000:
            raise VideoSourceCatalogError("reviewer_note must be at most 1000 characters")
        if decision == "accepted" and (not language_match or min(ratings.values()) < 3):
            raise VideoSourceCatalogError("Acceptance requires a language match and ratings of at least 3")
        data = self._read()
        source = next((item for item in data["sources"] if isinstance(item, dict) and item.get("source_id") == source_id), None)
        if source is None:
            raise VideoSourceCatalogError("Source was not found in the catalog")
        if source.get("domain") != "programming" or not source.get("curriculum_track_id"):
            raise VideoSourceCatalogError("Only a programming curriculum source can use this review")
        source["review_status"] = decision
        source["quality_review"] = {
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
            "language_match": language_match,
            "ratings_1_to_5": dict(ratings),
            "average_rating": round(sum(ratings.values()) / len(ratings), 2),
            "reviewer_note": reviewer_note.strip(),
            "method": "human_supplied_assessment",
        }
        # Rights and training approval are independent and remain unchanged.
        source["approved_for_training"] = False
        source["model_weights_updated"] = False
        self._write(data)
        return {
            "status": "review_recorded",
            "source_id": source_id,
            "review_status": decision,
            "quality_review": source["quality_review"],
            "rights_status": source.get("rights_status", "unknown"),
            "approved_for_training": False,
            "model_weights_updated": False,
            "note": "This records a human assessment only; it does not verify playback, grant rights, ingest media, or train ARIA.",
        }

    def curriculum_slot_status(self, *, curriculum_track_id: str | None = None) -> dict[str, Any]:
        """Show the four planned source slots for each language, without inventing URLs."""
        curriculum_path = self.root / "training" / "programming_language_curriculum.json"
        for candidate in (self.root / "training", curriculum_path):
            if candidate.is_symlink():
                raise VideoSourceCatalogError("Curriculum path cannot contain symbolic links")
        try:
            curriculum_path.resolve(strict=True).relative_to(self.root)
            curriculum = json.loads(curriculum_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            raise VideoSourceCatalogError("Programming curriculum could not be read safely") from exc
        tracks = curriculum.get("languages") if isinstance(curriculum, dict) else None
        if not isinstance(tracks, list) or len(tracks) != 150:
            raise VideoSourceCatalogError("Programming curriculum must contain 150 language tracks")
        if curriculum_track_id is not None and (
            not isinstance(curriculum_track_id, str)
            or not re.fullmatch(r"lang-\d{3}", curriculum_track_id)
        ):
            raise VideoSourceCatalogError("curriculum_track_id is invalid")
        selected = [
            track for track in tracks
            if isinstance(track, dict)
            and (curriculum_track_id is None or track.get("id") == curriculum_track_id)
        ]
        if curriculum_track_id is not None and not selected:
            raise VideoSourceCatalogError("Unknown programming curriculum track ID")
        catalog = self._read()
        by_slot = {
            (item.get("curriculum_track_id"), item.get("curriculum_slot")): item
            for item in catalog["sources"] if isinstance(item, dict)
            and item.get("curriculum_track_id") is not None
        }
        result = []
        for track in selected:
            slots = []
            for slot in range(1, 5):
                source = by_slot.get((track.get("id"), slot))
                slots.append({
                    "slot": slot,
                    "status": "catalogued" if source else "empty",
                    "source_id": source.get("source_id") if source else None,
                    "url": source.get("url") if source else None,
                    "title": source.get("title") if source else None,
                    "rights_status": source.get("rights_status") if source else None,
                    "review_status": source.get("review_status") if source else None,
                    "quality_review": source.get("quality_review") if source else None,
                    "ingestion_status": source.get("ingestion_status") if source else None,
                    "content_analysis_status": source.get("content_analysis_status") if source else None,
                })
            result.append({
                "track_id": track.get("id"),
                "language": track.get("name"),
                "slots": slots,
                "catalogued_slots": sum(1 for item in slots if item["status"] == "catalogued"),
                "empty_slots": sum(1 for item in slots if item["status"] == "empty"),
            })
        return {
            "track_count": len(result),
            "planned_slots": len(result) * 4,
            "catalogued_slots": sum(item["catalogued_slots"] for item in result),
            "empty_slots": sum(item["empty_slots"] for item in result),
            "tracks": result,
            "note": "Catalogued means only that a URL is assigned to a slot; it does not mean verified, authorized, analyzed, or learned.",
        }

    def _write(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Re-check every existing path component immediately before writing.
        cursor = self.root
        for part in Path(self.relative_path).parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise VideoSourceCatalogError("Symbolic links are not allowed in catalog paths")
        encoded = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if len(encoded) > MAX_CATALOG_BYTES:
            raise VideoSourceCatalogError("Updated catalog exceeds the configured size limit")
        fd, temp_name = tempfile.mkstemp(prefix=".video-catalog-", suffix=".tmp", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, self.path)
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass

    def register(self, registry: Any) -> None:
        """Register workspace-scoped add/list tools with bounded arguments/results."""
        from aria.agent_kernel import PermissionTier, ToolSpec

        registry.register(ToolSpec(
            "video.catalog_add_youtube",
            lambda args: self.add_youtube_source(
                args["url"], domain=args["domain"], title=args.get("title", ""),
                curriculum_track_id=args.get("curriculum_track_id"),
                curriculum_slot=args.get("curriculum_slot"),
            ),
            PermissionTier.WORKSPACE,
            "Add a user-supplied YouTube video URL to ARIA's catalog without fetching or analyzing it.",
            argument_types={"url": str, "domain": str, "title": str, "curriculum_track_id": str, "curriculum_slot": int},
            required_arguments=("url", "domain"),
            max_argument_bytes=4096,
            max_result_bytes=16384,
        ))
        registry.register(ToolSpec(
            "video.catalog_review_curriculum_source",
            lambda args: self.review_curriculum_source(
                args["source_id"],
                confirmed_source_id=args["confirmed_source_id"],
                decision=args["decision"],
                language_match=args["language_match"],
                ratings=args["ratings"],
                reviewer_note=args.get("reviewer_note", ""),
            ),
            PermissionTier.WORKSPACE,
            "Record a human quality assessment for a catalogued programming lesson; this does not verify rights or train the model.",
            argument_types={"source_id": str, "confirmed_source_id": str, "decision": str, "language_match": bool, "ratings": dict, "reviewer_note": str},
            required_arguments=("source_id", "confirmed_source_id", "decision", "language_match", "ratings"),
            max_argument_bytes=8192,
            max_result_bytes=8192,
        ))
        registry.register(ToolSpec(
            "video.curriculum_slots",
            lambda args: self.curriculum_slot_status(
                curriculum_track_id=args.get("curriculum_track_id")
            ),
            PermissionTier.READ_ONLY,
            "Show empty and catalogued source slots across the 150-language programming curriculum.",
            argument_types={"curriculum_track_id": str},
            required_arguments=(),
            max_argument_bytes=2048,
            max_result_bytes=1_048_576,
        ))
        registry.register(ToolSpec(
            "video.catalog_list",
            lambda args: self.list_sources(domain=args.get("domain"), limit=args.get("limit", 100)),
            PermissionTier.READ_ONLY,
            "List catalogued ARIA video sources and their ingestion/review status.",
            argument_types={"domain": str, "limit": int},
            max_argument_bytes=2048,
            max_result_bytes=65536,
        ))
