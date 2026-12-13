"""Durable, workspace-scoped knowledge storage for analyzed ARIA videos.

Records preserve domain, source provenance, timestamps, and evidence references.
They remain review-only; persistence never grants training approval.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from aria.agent_kernel import PermissionTier, ToolRegistry, ToolSpec


MAX_RECORDS_PER_BATCH = 300
MAX_RECORD_BYTES = 131_072
MAX_DATABASE_BYTES = 268_435_456
MAX_TOTAL_RECORDS = 100_000
ALLOWED_DOMAINS = {"blender", "programming", "general"}


def _search_tokens(value: str) -> set[str]:
    """Tokenize multilingual prose while preserving common code-language symbols."""
    return {
        token for token in re.findall(r"[\w+#.-]+", value.casefold(), flags=re.UNICODE)
        if token and token not in {".", "-", "+", "#"}
    }


class VideoKnowledgeStoreError(ValueError):
    """Raised when a knowledge-store path, record, or query is invalid."""


class VideoKnowledgeStore:
    """SQLite-backed durable knowledge library, confined to one workspace."""

    def __init__(
        self,
        workspace: str | os.PathLike[str],
        relative_path: str = ".aria/knowledge/video_knowledge.sqlite3",
    ) -> None:
        root = Path(workspace).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError("Knowledge workspace must be a directory")
        candidate = Path(relative_path)
        if candidate.is_absolute() or any(part in {"..", ""} for part in candidate.parts):
            raise VideoKnowledgeStoreError("Knowledge database path must be workspace-relative")
        cursor = root
        for part in candidate.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise VideoKnowledgeStoreError("Symbolic links are not allowed in knowledge-store paths")
        resolved = (root / candidate).resolve(strict=False)
        try:
            resolved.relative_to(root)
        except ValueError as exc:
            raise VideoKnowledgeStoreError("Knowledge database path escapes the workspace") from exc
        if resolved.exists() and (resolved.is_symlink() or not resolved.is_file()):
            raise VideoKnowledgeStoreError("Knowledge database must be a regular file")
        self.root = root
        self.path = resolved

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        cursor = self.root
        for part in self.path.parent.relative_to(self.root).parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise VideoKnowledgeStoreError("Symbolic links are not allowed in knowledge-store directories")
        if self.path.is_symlink():
            raise VideoKnowledgeStoreError("Knowledge database cannot be a symbolic link")
        if self.path.exists() and self.path.stat().st_size > MAX_DATABASE_BYTES:
            raise VideoKnowledgeStoreError("Knowledge database exceeds its size limit")
        connection = sqlite3.connect(str(self.path), timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("PRAGMA journal_mode = DELETE")
        connection.execute("PRAGMA synchronous = FULL")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS knowledge_records (
                record_id TEXT PRIMARY KEY,
                domain TEXT NOT NULL CHECK(domain IN ('blender','programming','general')),
                source_id TEXT NOT NULL,
                source_ref TEXT NOT NULL,
                event_index INTEGER NOT NULL,
                timestamp_seconds REAL NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                search_text TEXT NOT NULL,
                evidence_json TEXT NOT NULL,
                content_json TEXT NOT NULL,
                review_status TEXT NOT NULL DEFAULT 'pending',
                approved_for_training INTEGER NOT NULL DEFAULT 0 CHECK(approved_for_training IN (0, 1)),
                created_at TEXT NOT NULL
            )
            """
        )
        # Migrate older databases whose CHECK constraint permanently disabled training approval.
        schema_row = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'knowledge_records'"
        ).fetchone()
        if schema_row and "approved_for_training = 0" in (schema_row["sql"] or ""):
            connection.execute("ALTER TABLE knowledge_records RENAME TO knowledge_records_legacy_approval")
            connection.execute(
                """
                CREATE TABLE knowledge_records (
                    record_id TEXT PRIMARY KEY,
                    domain TEXT NOT NULL CHECK(domain IN ('blender','programming','general')),
                    source_id TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    event_index INTEGER NOT NULL,
                    timestamp_seconds REAL NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    search_text TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    content_json TEXT NOT NULL,
                    review_status TEXT NOT NULL DEFAULT 'pending',
                    approved_for_training INTEGER NOT NULL DEFAULT 0 CHECK(approved_for_training IN (0, 1)),
                    created_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                INSERT INTO knowledge_records
                SELECT record_id, domain, source_id, source_ref, event_index,
                       timestamp_seconds, title, summary, search_text, evidence_json,
                       content_json, review_status, approved_for_training, created_at
                FROM knowledge_records_legacy_approval
                """
            )
            connection.execute("DROP TABLE knowledge_records_legacy_approval")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_knowledge_domain_created ON knowledge_records(domain, created_at)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_knowledge_source ON knowledge_records(source_id)"
        )
        connection.commit()
        return connection

    @staticmethod
    def _json_bytes(value: Any) -> bytes:
        try:
            return json.dumps(
                value, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise VideoKnowledgeStoreError("Knowledge record must contain finite JSON values") from exc

    def add_records(
        self,
        records: Sequence[Mapping[str, Any]],
        *,
        domain: str,
        source_id: str,
        source_ref: str = "",
    ) -> dict[str, Any]:
        if domain not in ALLOWED_DOMAINS:
            raise VideoKnowledgeStoreError("Unsupported knowledge domain")
        if not isinstance(source_id, str) or not source_id.strip() or len(source_id) > 512:
            raise VideoKnowledgeStoreError("source_id must contain 1 to 512 characters")
        if not isinstance(source_ref, str) or len(source_ref) > 2048:
            raise VideoKnowledgeStoreError("source_ref is invalid")
        if not isinstance(records, Sequence) or isinstance(records, (str, bytes)) or len(records) > MAX_RECORDS_PER_BATCH:
            raise VideoKnowledgeStoreError("Knowledge batch must contain at most 300 records")

        prepared: list[tuple[Any, ...]] = []
        now = datetime.now(timezone.utc).isoformat()
        for index, record in enumerate(records):
            if not isinstance(record, Mapping):
                raise VideoKnowledgeStoreError("Every knowledge record must be an object")
            title = record.get("title", "Untitled video observation")
            summary = record.get("summary", "")
            search_text = record.get("search_text", "")
            timestamp = record.get("timestamp_seconds", 0.0)
            if (
                not isinstance(title, str) or not title.strip() or len(title) > 240
                or not isinstance(summary, str) or len(summary) > 4000
                or not isinstance(search_text, str) or len(search_text) > 16000
                or isinstance(timestamp, bool) or not isinstance(timestamp, (int, float))
                or not math.isfinite(float(timestamp)) or float(timestamp) < 0
            ):
                raise VideoKnowledgeStoreError("Knowledge record fields are invalid")
            evidence = {
                "visual": record.get("visual_evidence", []),
                "audio": record.get("audio_evidence", []),
                "ocr": record.get("ocr_evidence", []),
            }
            for key, refs in evidence.items():
                if not isinstance(refs, list) or len(refs) > 100 or any(type(item) is not int or item < 0 for item in refs):
                    raise VideoKnowledgeStoreError("Evidence references are invalid")
            event_index = record.get("event_index", index)
            if type(event_index) is not int or not 0 <= event_index <= 100_000:
                raise VideoKnowledgeStoreError("event_index is invalid")
            content = dict(record)
            content.update({
                "domain": domain,
                "source_id": source_id,
                "source_ref": source_ref,
                "review_status": "pending",
                "approved_for_training": False,
            })
            encoded = self._json_bytes(content)
            if len(encoded) > MAX_RECORD_BYTES:
                raise VideoKnowledgeStoreError("A knowledge record exceeds its byte limit")
            record_id = hashlib.sha256(
                f"{domain}\0{source_id}\0{event_index}\0{float(timestamp):.3f}\0{summary}".encode("utf-8")
            ).hexdigest()
            prepared.append((
                record_id, domain, source_id, source_ref, event_index, float(timestamp),
                title.strip(), summary, search_text,
                self._json_bytes(evidence).decode("utf-8"),
                encoded.decode("utf-8"), "pending", 0, now,
            ))

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute("SELECT COUNT(*) FROM knowledge_records").fetchone()[0]
            if current + len(prepared) > MAX_TOTAL_RECORDS:
                raise VideoKnowledgeStoreError("Knowledge library has reached its record limit")
            before = connection.total_changes
            connection.executemany(
                """
                INSERT OR IGNORE INTO knowledge_records (
                    record_id, domain, source_id, source_ref, event_index,
                    timestamp_seconds, title, summary, search_text, evidence_json,
                    content_json, review_status, approved_for_training, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                prepared,
            )
            inserted = connection.total_changes - before
            connection.commit()
            return {
                "status": "stored",
                "inserted": inserted,
                "duplicates_skipped": len(prepared) - inserted,
                "review_status": "pending",
                "approved_for_training": False,
            }
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def search(
        self, query: str, *, domain: str | None = None, limit: int = 10
    ) -> dict[str, Any]:
        if not isinstance(query, str) or not query.strip() or len(query) > 500:
            raise VideoKnowledgeStoreError("Search query must contain 1 to 500 characters")
        if domain is not None and domain not in ALLOWED_DOMAINS:
            raise VideoKnowledgeStoreError("Unsupported search domain")
        if type(limit) is not int or not 1 <= limit <= 50:
            raise VideoKnowledgeStoreError("limit must be between 1 and 50")
        terms = _search_tokens(query)
        if not terms:
            return {"count": 0, "results": [], "method": "lexical_token_overlap"}
        connection = self._connect()
        try:
            if domain:
                rows = connection.execute(
                    "SELECT * FROM knowledge_records WHERE domain = ? ORDER BY created_at DESC LIMIT 10000",
                    (domain,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT * FROM knowledge_records ORDER BY created_at DESC LIMIT 10000"
                ).fetchall()
        finally:
            connection.close()
        ranked = []
        for row in rows:
            # Rejected observations must never re-enter learner-facing retrieval.
            if row["review_status"] == "rejected":
                continue
            tokens = _search_tokens(row["search_text"])
            overlap = terms & tokens
            if overlap:
                ranked.append((len(overlap) / len(terms), row))
        ranked.sort(key=lambda item: (item[0], item[1]["created_at"]), reverse=True)
        results = []
        for score, row in ranked[:limit]:
            content = json.loads(row["content_json"])
            details = {
                key: content[key]
                for key in ("confidence", "uncertainty", "review_required")
                if key in content
            }
            if "domain_context" in content:
                details["domain_context_excerpt"] = json.dumps(
                    content["domain_context"], ensure_ascii=False, default=str
                )[:2000]
            results.append({
                "match_score": round(score, 4),
                "record_id": row["record_id"],
                "domain": row["domain"],
                "source_id": row["source_id"],
                "source_ref": row["source_ref"],
                "timestamp_seconds": row["timestamp_seconds"],
                "title": row["title"],
                "summary": row["summary"],
                "evidence": json.loads(row["evidence_json"]),
                "details": details,
                "review_status": row["review_status"],
                "approved_for_training": bool(row["approved_for_training"]),
            })
        return {
            "count": len(results),
            "results": results,
            "method": "lexical_token_overlap",
            "limitations": "Keyword overlap only; results are not semantic matches and do not imply training approval.",
        }

    def related(
        self,
        query: str,
        *,
        domain: str | None = None,
        limit: int = 10,
        include_pending: bool = True,
        allow_cross_domain: bool = False,
    ) -> dict[str, Any]:
        """Find evidence-linked records related by explicit shared vocabulary.

        This is a lexical relationship hint, not a semantic or causal graph.
        Rejected records are always excluded.
        """
        if not isinstance(query, str) or not query.strip() or len(query) > 500:
            raise VideoKnowledgeStoreError("Related query must contain 1 to 500 characters")
        if domain is not None and domain not in ALLOWED_DOMAINS:
            raise VideoKnowledgeStoreError("Unsupported knowledge domain")
        if type(limit) is not int or not 1 <= limit <= 25:
            raise VideoKnowledgeStoreError("limit must be between 1 and 25")
        if type(include_pending) is not bool or type(allow_cross_domain) is not bool:
            raise VideoKnowledgeStoreError("Related-search flags must be booleans")
        query_terms = _search_tokens(query)
        if not query_terms:
            return {"seed_count": 0, "links": [], "method": "shared_lexical_evidence"}
        connection = self._connect()
        try:
            rows = connection.execute(
                """SELECT record_id, domain, source_id, source_ref, timestamp_seconds,
                          title, summary, search_text, evidence_json, content_json,
                          review_status, approved_for_training, created_at
                   FROM knowledge_records ORDER BY created_at DESC LIMIT 10000"""
            ).fetchall()
        finally:
            connection.close()

        eligible = [
            row for row in rows
            if row["review_status"] != "rejected"
            and (include_pending or row["review_status"] == "accepted")
            and (allow_cross_domain or domain is None or row["domain"] == domain)
        ]
        token_sets = {row["record_id"]: _search_tokens(
            " ".join((row["title"], row["summary"], row["search_text"]))
        ) for row in eligible}
        seeds = []
        for row in eligible:
            if domain is not None and row["domain"] != domain:
                continue
            overlap = query_terms & token_sets[row["record_id"]]
            if overlap:
                seeds.append((len(overlap) / len(query_terms), row, overlap))
        seeds.sort(key=lambda item: (item[0], item[1]["created_at"]), reverse=True)
        seeds = seeds[:3]
        links = []
        seen_pairs: set[tuple[str, str]] = set()
        for seed_score, seed, seed_terms in seeds:
            candidates = []
            for candidate in eligible:
                if candidate["record_id"] == seed["record_id"]:
                    continue
                if not allow_cross_domain and candidate["domain"] != seed["domain"]:
                    continue
                shared = seed_terms & token_sets[candidate["record_id"]]
                # Require at least two shared terms, or one distinctive technical token.
                distinctive = {term for term in shared if len(term) >= 5 or any(ch in term for ch in "+#_.")}
                if len(shared) < 2 and not distinctive:
                    continue
                score = len(shared) / max(1, len(seed_terms))
                candidates.append((score, candidate, shared))
            candidates.sort(key=lambda item: (item[0], item[1]["created_at"]), reverse=True)
            for score, candidate, shared in candidates[:limit]:
                pair = tuple(sorted((seed["record_id"], candidate["record_id"])))
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)
                links.append({
                    "relationship_type": "shared_terms",
                    "match_score": round(score, 4),
                    "shared_terms": sorted(shared)[:20],
                    "reason": "These records use overlapping source-derived terms; this does not establish semantic equivalence or causation.",
                    "seed": {
                        "record_id": seed["record_id"], "domain": seed["domain"],
                        "source_id": seed["source_id"], "source_ref": seed["source_ref"],
                        "timestamp_seconds": seed["timestamp_seconds"],
                        "title": seed["title"], "summary": seed["summary"],
                        "evidence": json.loads(seed["evidence_json"]),
                        "review_status": seed["review_status"],
                    },
                    "related": {
                        "record_id": candidate["record_id"], "domain": candidate["domain"],
                        "source_id": candidate["source_id"], "source_ref": candidate["source_ref"],
                        "timestamp_seconds": candidate["timestamp_seconds"],
                        "title": candidate["title"], "summary": candidate["summary"],
                        "evidence": json.loads(candidate["evidence_json"]),
                        "review_status": candidate["review_status"],
                        "approved_for_training": bool(candidate["approved_for_training"]),
                    },
                })
        links.sort(key=lambda item: item["match_score"], reverse=True)
        return {
            "seed_count": len(seeds),
            "links": links[:limit],
            "method": "shared_lexical_evidence",
            "filters": {
                "domain": domain, "include_pending": include_pending,
                "allow_cross_domain": allow_cross_domain,
                "rejected_records_excluded": True,
            },
            "limitations": "Keyword overlap only. Links are review hints, not semantic matches, causal claims, or training approval.",
        }

    def compare(
        self,
        query: str,
        *,
        domain: str | None = None,
        limit: int = 10,
        include_pending: bool = True,
    ) -> dict[str, Any]:
        """Surface differing observed values for human verification, not verdicts."""
        if not isinstance(query, str) or not query.strip() or len(query) > 500:
            raise VideoKnowledgeStoreError("Comparison query must contain 1 to 500 characters")
        if domain is not None and domain not in ALLOWED_DOMAINS:
            raise VideoKnowledgeStoreError("Unsupported knowledge domain")
        if type(limit) is not int or not 1 <= limit <= 25:
            raise VideoKnowledgeStoreError("Comparison limit must be between 1 and 25")
        if type(include_pending) is not bool:
            raise VideoKnowledgeStoreError("include_pending must be a boolean")
        terms = _search_tokens(query)
        if not terms:
            return {"candidate_count": 0, "candidates": [], "method": "explicit_field_value_comparison"}
        connection = self._connect()
        try:
            rows = connection.execute(
                """SELECT record_id, domain, source_id, source_ref, timestamp_seconds,
                          title, summary, search_text, evidence_json, content_json,
                          review_status, approved_for_training, created_at
                   FROM knowledge_records ORDER BY created_at DESC LIMIT 10000"""
            ).fetchall()
        finally:
            connection.close()

        matched = []
        for row in rows:
            if row["review_status"] == "rejected":
                continue
            if not include_pending and row["review_status"] != "accepted":
                continue
            if domain is not None and row["domain"] != domain:
                continue
            tokens = _search_tokens(" ".join((row["title"], row["summary"], row["search_text"])))
            overlap = terms & tokens
            if overlap:
                matched.append((len(overlap) / len(terms), row, json.loads(row["content_json"])))
        matched.sort(key=lambda item: (item[0], item[1]["created_at"]), reverse=True)
        matched = matched[:100]
        candidates = []
        for index, (left_score, left, left_content) in enumerate(matched):
            def observed_fields(content: Mapping[str, Any]) -> dict[str, Any]:
                fields: dict[str, Any] = {}
                for container_key in ("parameters_observed", "domain_context"):
                    container = content.get(container_key)
                    if isinstance(container, Mapping):
                        for key, value in list(container.items())[:100]:
                            if isinstance(value, (str, int, float, bool)) and value is not None:
                                fields[f"{container_key}.{key}"] = value
                return fields

            left_fields = observed_fields(left_content)
            for right_score, right, right_content in matched[index + 1:]:
                if left["source_id"] == right["source_id"]:
                    continue
                if left["domain"] != right["domain"]:
                    continue
                right_fields = observed_fields(right_content)
                disagreements = []
                for field in sorted(left_fields.keys() & right_fields.keys()):
                    first, second = left_fields[field], right_fields[field]
                    if type(first) is not type(second):
                        continue
                    same = (
                        first.strip().casefold() == second.strip().casefold()
                        if isinstance(first, str) else first == second
                    )
                    if not same:
                        disagreements.append({
                            "field": field,
                            "first_observed_value": first,
                            "second_observed_value": second,
                        })
                if not disagreements:
                    continue
                candidates.append({
                    "status": "human_verification_required",
                    "relationship_type": "different_values_same_field",
                    "shared_query_score": round(min(left_score, right_score), 4),
                    "differences": disagreements[:20],
                    "warning": "Different values may reflect different versions, settings, contexts, or extraction errors; this is not proof of a contradiction.",
                    "first_source": {
                        "record_id": left["record_id"], "domain": left["domain"],
                        "source_id": left["source_id"], "source_ref": left["source_ref"],
                        "timestamp_seconds": left["timestamp_seconds"],
                        "title": left["title"], "summary": left["summary"],
                        "evidence": json.loads(left["evidence_json"]),
                        "review_status": left["review_status"],
                    },
                    "second_source": {
                        "record_id": right["record_id"], "domain": right["domain"],
                        "source_id": right["source_id"], "source_ref": right["source_ref"],
                        "timestamp_seconds": right["timestamp_seconds"],
                        "title": right["title"], "summary": right["summary"],
                        "evidence": json.loads(right["evidence_json"]),
                        "review_status": right["review_status"],
                    },
                })
                if len(candidates) >= limit:
                    break
            if len(candidates) >= limit:
                break
        return {
            "candidate_count": len(candidates),
            "candidates": candidates,
            "method": "explicit_field_value_comparison",
            "limitations": "Only same-named structured fields are compared. Differences are review candidates, not verified contradictions; source context and versions must be checked by a human.",
        }

    def draft_lesson(
        self,
        query: str,
        *,
        domain: str,
        limit: int = 20,
        include_pending: bool = False,
    ) -> dict[str, Any]:
        """Compose a source-cited lesson outline from reviewed knowledge records.

        The outline preserves each observation as a separate source-linked unit.
        It does not invent prerequisites, fill gaps, validate code, or train a model.
        """
        if not isinstance(query, str) or not query.strip() or len(query) > 500:
            raise VideoKnowledgeStoreError("Lesson query must contain 1 to 500 characters")
        if domain not in ALLOWED_DOMAINS:
            raise VideoKnowledgeStoreError("A single supported lesson domain is required")
        if type(limit) is not int or not 2 <= limit <= 50:
            raise VideoKnowledgeStoreError("Lesson limit must be between 2 and 50")
        if type(include_pending) is not bool:
            raise VideoKnowledgeStoreError("include_pending must be a boolean")
        terms = _search_tokens(query)
        if not terms:
            return {
                "status": "insufficient_evidence", "topic_query": query,
                "domain": domain, "source_count": 0, "sections": [],
                "limitations": ["No searchable topic terms were found."],
            }
        connection = self._connect()
        try:
            rows = connection.execute(
                """SELECT record_id, domain, source_id, source_ref, event_index,
                          timestamp_seconds, title, summary, search_text,
                          evidence_json, content_json, review_status,
                          approved_for_training, created_at
                   FROM knowledge_records
                   WHERE domain = ?
                   ORDER BY created_at DESC LIMIT 10000""",
                (domain,),
            ).fetchall()
        finally:
            connection.close()

        matches = []
        for row in rows:
            if row["review_status"] == "rejected":
                continue
            if not include_pending and row["review_status"] != "accepted":
                continue
            content_data = json.loads(row["content_json"])
            searchable = " ".join((
                row["title"], row["summary"], row["search_text"],
                json.dumps(content_data.get("domain_context", {}), ensure_ascii=False, default=str),
            ))
            overlap = terms & _search_tokens(searchable)
            if overlap:
                matches.append((len(overlap) / len(terms), row, content_data, overlap))
        matches.sort(key=lambda item: (item[0], item[1]["created_at"]), reverse=True)
        matches = matches[:limit]
        source_ids = {row["source_id"] for _, row, _, _ in matches}
        sections = []
        objectives = []
        references = []
        for score, row, record, overlap in matches:
            context = record.get("domain_context", {})
            if not isinstance(context, Mapping):
                context = {}
            evidence = json.loads(row["evidence_json"])
            section = {
                "record_id": row["record_id"],
                "section_title": row["title"],
                "source_observation": row["summary"],
                "source_id": row["source_id"],
                "source_ref": row["source_ref"],
                "timestamp_seconds": row["timestamp_seconds"],
                "event_index": row["event_index"],
                "evidence": evidence,
                "review_status": row["review_status"],
                "match_score": round(score, 4),
                "observed_context": {
                    str(key): value for key, value in list(context.items())[:30]
                    if isinstance(key, str)
                },
                "confidence": record.get("confidence"),
                "uncertainty": record.get("uncertainty", ""),
                "review_required": bool(record.get("review_required", True)),
            }
            sections.append(section)
            if row["summary"]:
                objectives.append({
                    "objective": row["summary"],
                    "source_id": row["source_id"],
                    "timestamp_seconds": row["timestamp_seconds"],
                    "evidence": evidence,
                })
            references.append({
                "record_id": row["record_id"],
                "source_id": row["source_id"],
                "source_ref": row["source_ref"],
                "timestamp_seconds": row["timestamp_seconds"],
                "event_index": row["event_index"],
                "evidence": evidence,
                "review_status": row["review_status"],
            })

        # Keep topic-level disagreements visible; never silently choose a value.
        differences = self.compare(
            query, domain=domain, limit=20, include_pending=include_pending
        )
        source_disagreement_candidates = differences.get("candidates", [])
        # Generate only source-recall activities; do not invent steps or runnable code.
        practice_exercises = []
        review_questions = []
        for section_index, section in enumerate(sections[:10]):
            observation = section["source_observation"].strip()
            if not observation:
                continue
            citation = {
                "record_id": section["record_id"],
                "source_id": section["source_id"],
                "source_ref": section["source_ref"],
                "timestamp_seconds": section["timestamp_seconds"],
                "event_index": section["event_index"],
                "evidence": section["evidence"],
            }
            practice_exercises.append({
                "exercise_type": "explain_source_observation",
                "prompt": (
                    "Videodaki bu gözlemi kendi sözlerinle açıkla; yalnızca "
                    "kaynağın gerçekten gösterdiği veya söylediği noktaları belirt."
                ),
                "source_observation": observation,
                "evidence_reference": citation,
                "expected_answer_basis": observation,
                "evaluation": {
                    "criteria": ["Açıklama kaynak gözlemiyle tutarlı olmalı."],
                    "unsupported_details_count_as_unverified": True,
                    "automatic_execution": False,
                    "automatic_grading": False,
                },
                "status": "human_review_required",
            })
            review_questions.append({
                "question": "Bu kaynak bölümünde hangi olay veya kavram gözlemleniyor?",
                "answer_basis": observation,
                "evidence_reference": citation,
                "status": "source_recall_only",
            })
        status = "draft" if len(source_ids) >= 2 and sections else "insufficient_evidence"
        return {
            "status": status,
            "topic_query": query,
            "domain": domain,
            "source_count": len(source_ids),
            "record_count": len(sections),
            "review_policy": {
                "accepted_only_by_default": True,
                "include_pending_requested": include_pending,
                "rejected_records_excluded": True,
            },
            "learning_objectives": objectives[:20],
            "sections": sections,
            "practice_exercises": practice_exercises,
            "review_questions": review_questions,
            "unresolved_value_differences": source_disagreement_candidates,
            "references": references,
            "quality": {
                "evidence_coverage": "source references and available visual/audio/OCR indexes retained per section",
                "requires_human_review": True,
                "code_correctness_verified": False,
                "prerequisites_inferred": False,
                "course_certified": False,
                "model_weights_updated": False,
                "approved_for_training": False,
            },
            "limitations": [
                "This is a retrieval-based lesson draft, not model training.",
                "Sections preserve source observations; chronology across different videos is not treated as a dependency order.",
                "No missing steps, prerequisites, code, outputs, or explanations are invented.",
                "Practice and review prompts are limited to source recall; they are not adaptive teaching or automatically graded.",
                "Different observed values remain unresolved for human verification.",
            ],
        }

    def review_queue(
        self, *, domain: str | None = None, limit: int = 25
    ) -> dict[str, Any]:
        if domain is not None and domain not in ALLOWED_DOMAINS:
            raise VideoKnowledgeStoreError("Unsupported review domain")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise VideoKnowledgeStoreError("limit must be between 1 and 100")
        connection = self._connect()
        try:
            if domain:
                rows = connection.execute(
                    """SELECT record_id, domain, source_id, source_ref,
                              timestamp_seconds, title, summary, evidence_json,
                              review_status
                       FROM knowledge_records
                       WHERE review_status = 'pending' AND domain = ?
                       ORDER BY created_at ASC LIMIT ?""",
                    (domain, limit),
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT record_id, domain, source_id, source_ref,
                              timestamp_seconds, title, summary, evidence_json,
                              review_status
                       FROM knowledge_records
                       WHERE review_status = 'pending'
                       ORDER BY created_at ASC LIMIT ?""",
                    (limit,),
                ).fetchall()
            total = connection.execute(
                "SELECT COUNT(*) FROM knowledge_records WHERE review_status = 'pending'"
            ).fetchone()[0]
            return {
                "count": len(rows),
                "pending_total": total,
                "has_more": total > len(rows),
                "items": [{
                    "record_id": row["record_id"],
                    "domain": row["domain"],
                    "source_id": row["source_id"],
                    "source_ref": row["source_ref"],
                    "timestamp_seconds": row["timestamp_seconds"],
                    "title": row["title"],
                    "summary": row["summary"],
                    "evidence": json.loads(row["evidence_json"]),
                    "review_status": row["review_status"],
                } for row in rows],
            }
        finally:
            connection.close()

    def review_record(
        self,
        record_id: str,
        *,
        decision: str,
        confirmation: str,
        reviewer_note: str = "",
    ) -> dict[str, Any]:
        if not isinstance(record_id, str) or not re.fullmatch(r"[0-9a-f]{64}", record_id):
            raise VideoKnowledgeStoreError("record_id must be a full record identifier")
        if confirmation != record_id:
            raise VideoKnowledgeStoreError("Review confirmation must exactly match the full record identifier")
        if decision not in {"accepted", "rejected", "needs_correction"}:
            raise VideoKnowledgeStoreError("Decision must be accepted, rejected, or needs_correction")
        if not isinstance(reviewer_note, str) or len(reviewer_note) > 2000:
            raise VideoKnowledgeStoreError("reviewer_note must be at most 2000 characters")
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT content_json, review_status FROM knowledge_records WHERE record_id = ?",
                (record_id,),
            ).fetchone()
            if row is None:
                raise VideoKnowledgeStoreError("Knowledge record was not found")
            if row["review_status"] != "pending":
                raise VideoKnowledgeStoreError("Only pending records can be reviewed")
            content = json.loads(row["content_json"])
            content["review"] = {
                "decision": decision,
                "reviewer_note": reviewer_note.strip(),
                "reviewed_at": datetime.now(timezone.utc).isoformat(),
            }
            content["approved_for_training"] = False
            connection.execute(
                """UPDATE knowledge_records
                   SET review_status = ?, content_json = ?, approved_for_training = 0
                   WHERE record_id = ? AND review_status = 'pending'""",
                (decision, self._json_bytes(content).decode("utf-8"), record_id),
            )
            connection.commit()
            return {
                "record_id": record_id,
                "review_status": decision,
                "reviewer_note": reviewer_note.strip(),
                "approved_for_training": False,
                "model_weights_updated": False,
            }
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def approve_for_training(
        self,
        record_id: str,
        *,
        confirmation: str,
        license_name: str,
        license_url: str,
        permission_basis: str,
        reviewer: str,
        review_date: str,
    ) -> dict[str, Any]:
        """Explicitly approve an accepted record after a human verifies training rights."""
        if not isinstance(record_id, str) or not re.fullmatch(r"[0-9a-f]{64}", record_id):
            raise VideoKnowledgeStoreError("record_id must be a full record identifier")
        if confirmation != record_id:
            raise VideoKnowledgeStoreError("Training approval confirmation must match the full record identifier")
        fields = {
            "license_name": license_name,
            "permission_basis": permission_basis,
            "reviewer": reviewer,
        }
        for name, value in fields.items():
            if not isinstance(value, str) or not value.strip() or len(value) > 1000:
                raise VideoKnowledgeStoreError(f"{name} is required and must be at most 1000 characters")
        if not isinstance(license_url, str) or len(license_url) > 2048:
            raise VideoKnowledgeStoreError("license_url is invalid")
        from urllib.parse import urlparse
        parsed = urlparse(license_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise VideoKnowledgeStoreError("license_url must be an HTTPS URL")
        try:
            parsed_date = datetime.strptime(review_date, "%Y-%m-%d").date()
            if parsed_date.isoformat() != review_date:
                raise ValueError
        except (TypeError, ValueError) as exc:
            raise VideoKnowledgeStoreError("review_date must use YYYY-MM-DD format") from exc

        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT content_json, review_status, approved_for_training FROM knowledge_records WHERE record_id = ?",
                (record_id,),
            ).fetchone()
            if row is None:
                raise VideoKnowledgeStoreError("Knowledge record was not found")
            if row["review_status"] != "accepted":
                raise VideoKnowledgeStoreError("Only accepted records can be approved for training")
            if row["approved_for_training"]:
                raise VideoKnowledgeStoreError("Record is already approved for training")
            content = json.loads(row["content_json"])
            content["training_rights_review"] = {
                "license_name": license_name.strip(),
                "license_url": license_url.strip(),
                "permission_basis": permission_basis.strip(),
                "reviewer": reviewer.strip(),
                "review_date": review_date,
                "human_verified": True,
            }
            content["approved_for_training"] = True
            content["upstream_sources_reviewed"] = True
            connection.execute(
                "UPDATE knowledge_records SET content_json = ?, approved_for_training = 1 WHERE record_id = ?",
                (self._json_bytes(content).decode("utf-8"), record_id),
            )
            connection.commit()
            return {
                "record_id": record_id,
                "review_status": "accepted",
                "approved_for_training": True,
                "rights_review": content["training_rights_review"],
                "model_weights_updated": False,
            }
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def topic_progress(
        self,
        query: str,
        *,
        domain: str,
        include_pending: bool = False,
        limit: int = 100,
    ) -> dict[str, Any]:
        """Report source/evidence coverage for a topic, never learner mastery."""
        if not isinstance(query, str) or not query.strip() or len(query) > 500:
            raise VideoKnowledgeStoreError("Topic query must contain 1 to 500 characters")
        if domain not in ALLOWED_DOMAINS:
            raise VideoKnowledgeStoreError("Unsupported knowledge domain")
        if type(include_pending) is not bool:
            raise VideoKnowledgeStoreError("include_pending must be a boolean")
        if type(limit) is not int or not 1 <= limit <= 500:
            raise VideoKnowledgeStoreError("Topic progress limit must be between 1 and 500")
        terms = _search_tokens(query)
        if not terms:
            return {
                "query": query, "domain": domain, "matched_records": 0,
                "status": "insufficient_evidence", "source_count": 0,
                "evidence_coverage": {"records_with_evidence": 0, "records_without_evidence": 0, "percent": None},
                "review_status_counts": {}, "observed_event_types": [],
                "content_coverage_is_not_mastery": True,
                "learner_mastery_measured": False,
            }

        connection = self._connect()
        try:
            rows = connection.execute(
                """SELECT record_id, source_id, source_ref, event_index, timestamp_seconds,
                          title, summary, search_text, evidence_json, content_json,
                          review_status, approved_for_training
                   FROM knowledge_records WHERE domain = ?
                   ORDER BY created_at DESC LIMIT 10000""",
                (domain,),
            ).fetchall()
        finally:
            connection.close()

        matched = []
        for row in rows:
            searchable = " ".join((row["title"], row["summary"], row["search_text"]))
            overlap = terms & _search_tokens(searchable)
            if overlap:
                matched.append((len(overlap) / len(terms), row))
        matched.sort(key=lambda item: (item[0], item[1]["timestamp_seconds"]), reverse=True)
        matched = matched[:limit]

        status_counts: dict[str, int] = {}
        for _, row in matched:
            status = row["review_status"]
            status_counts[status] = status_counts.get(status, 0) + 1

        active = [
            row for _, row in matched
            if row["review_status"] == "accepted"
            or (include_pending and row["review_status"] == "pending")
        ]
        sources = {row["source_id"] for row in active}
        with_evidence = 0
        event_types: dict[str, int] = {}
        evidence_types = {"visual": 0, "audio": 0, "ocr": 0}
        observations = []
        for row in active:
            evidence = json.loads(row["evidence_json"])
            has_evidence = any(evidence.get(kind) for kind in evidence_types)
            if has_evidence:
                with_evidence += 1
            for kind in evidence_types:
                if evidence.get(kind):
                    evidence_types[kind] += 1
            details = json.loads(row["content_json"])
            event_type = details.get("event_type")
            if isinstance(event_type, str) and event_type.strip():
                event_types[event_type] = event_types.get(event_type, 0) + 1
            observations.append({
                "record_id": row["record_id"],
                "source_id": row["source_id"],
                "source_ref": row["source_ref"],
                "timestamp_seconds": row["timestamp_seconds"],
                "event_index": row["event_index"],
                "title": row["title"],
                "summary": row["summary"],
                "evidence": evidence,
                "review_status": row["review_status"],
                "approved_for_training": bool(row["approved_for_training"]),
            })

        active_count = len(active)
        return {
            "query": query,
            "domain": domain,
            "status": "coverage_found" if active_count else "insufficient_evidence",
            "matched_records": len(matched),
            "active_records": active_count,
            "source_count": len(sources),
            "review_status_counts": status_counts,
            "pending_excluded_from_active_coverage": not include_pending,
            "rejected_records_excluded_from_active_coverage": True,
            "evidence_coverage": {
                "records_with_evidence": with_evidence,
                "records_without_evidence": active_count - with_evidence,
                "percent": round(100 * with_evidence / active_count, 1) if active_count else None,
                "by_type_record_counts": evidence_types,
            },
            "observed_event_types": [
                {"event_type": name, "record_count": count}
                for name, count in sorted(event_types.items(), key=lambda item: (-item[1], item[0]))[:30]
            ],
            "source_linked_observations": observations[:50],
            "coverage_definition": (
                "Lexical topic matches among stored records in this domain. Evidence coverage is the share "
                "of active records with at least one visual, audio, or OCR reference; it is not topic mastery."
            ),
            "content_coverage_is_not_mastery": True,
            "learner_mastery_measured": False,
            "model_weights_updated": False,
        }

    def curriculum_coverage(
        self,
        *,
        include_pending: bool = False,
        limit_per_track: int = 100,
    ) -> dict[str, Any]:
        """Map stored source knowledge onto planned language and Blender tracks."""
        if type(include_pending) is not bool:
            raise VideoKnowledgeStoreError("include_pending must be a boolean")
        if type(limit_per_track) is not int or not 1 <= limit_per_track <= 500:
            raise VideoKnowledgeStoreError("limit_per_track must be between 1 and 500")
        curriculum_path = self.root / "training" / "programming_language_curriculum.json"
        for candidate in (self.root / "training", curriculum_path):
            if candidate.is_symlink():
                raise VideoKnowledgeStoreError("Curriculum path cannot contain symbolic links")
        try:
            curriculum_path.resolve(strict=True).relative_to(self.root)
            curriculum = json.loads(curriculum_path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise VideoKnowledgeStoreError("Programming curriculum file is missing from this workspace") from exc
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            raise VideoKnowledgeStoreError("Programming curriculum could not be read safely") from exc
        languages = curriculum.get("languages")
        specialties = curriculum.get("specialty_tracks", [])
        if not isinstance(languages, list) or len(languages) != 150 or not isinstance(specialties, list):
            raise VideoKnowledgeStoreError("Curriculum structure does not match the expected 150-language plan")

        connection = self._connect()
        try:
            rows = connection.execute(
                """SELECT record_id, domain, source_id, source_ref, timestamp_seconds,
                          title, summary, search_text, evidence_json, content_json,
                          review_status, approved_for_training
                   FROM knowledge_records ORDER BY created_at DESC LIMIT 10000"""
            ).fetchall()
        finally:
            connection.close()
        eligible = [
            row for row in rows
            if row["review_status"] == "accepted"
            or (include_pending and row["review_status"] == "pending")
        ]

        def linked_records(name: str, domain: str) -> list[sqlite3.Row]:
            terms = _search_tokens(name)
            if not terms:
                return []
            if len(terms) == 1 and len(next(iter(terms))) == 1:
                escaped = re.escape(name)
                phrase = re.compile(
                    r"(?:\b" + escaped + r"\s+(?:programming|language)\b"
                    r"|\b(?:programming|language)\s+" + escaped + r"\b)",
                    re.IGNORECASE,
                )
                matches = [
                    row for row in eligible if row["domain"] == domain
                    and phrase.search(" ".join((row["title"], row["summary"], row["search_text"])))
                ]
            else:
                matches = [
                    row for row in eligible if row["domain"] == domain
                    and terms.issubset(_search_tokens(
                        " ".join((row["title"], row["summary"], row["search_text"]))
                    ))
                ]
            return matches[:limit_per_track]

        language_tracks = []
        covered = 0
        total_records = 0
        for item in languages:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                continue
            name = item["name"]
            records = linked_records(name, "programming")
            covered += bool(records)
            total_records += len(records)
            counts: dict[str, int] = {}
            for row in records:
                counts[row["review_status"]] = counts.get(row["review_status"], 0) + 1
            language_tracks.append({
                "id": item.get("id"), "name": name, "category": item.get("category"),
                "planned_video_slots": item.get("target_videos", 0),
                "linked_knowledge_records": len(records),
                "distinct_sources": len({row["source_id"] for row in records}),
                "review_status_counts": counts,
                "coverage_status": "source_knowledge_found" if records else "no_source_knowledge_yet",
                "source_link_method": "exact_name_token_match",
            })

        blender_areas = []
        for specialty in specialties:
            if not isinstance(specialty, dict) or specialty.get("domain") != "blender":
                continue
            areas = specialty.get("focus_areas", [])
            if not isinstance(areas, list):
                continue
            for area in areas:
                if not isinstance(area, str):
                    continue
                records = linked_records(area, "blender")
                blender_areas.append({
                    "focus_area": area,
                    "linked_knowledge_records": len(records),
                    "distinct_sources": len({row["source_id"] for row in records}),
                    "coverage_status": "source_knowledge_found" if records else "no_source_knowledge_yet",
                })

        return {
            "curriculum": {
                "planned_language_tracks": len(language_tracks),
                "planned_video_slots": curriculum.get("target_video_count", 600),
                "covered_language_tracks_with_knowledge": covered,
                "language_track_coverage_percent": round(100 * covered / len(language_tracks), 1) if language_tracks else 0.0,
                "linked_programming_knowledge_records": total_records,
            },
            "language_tracks": language_tracks,
            "blender_specialty": {
                "focus_area_count": len(blender_areas),
                "focus_areas_with_knowledge": sum(x["linked_knowledge_records"] > 0 for x in blender_areas),
                "focus_areas": blender_areas,
            },
            "filters": {
                "include_pending": include_pending,
                "accepted_records_included": True,
                "rejected_and_needs_correction_excluded": True,
                "domain_separation_preserved": True,
            },
            "limitations": (
                "Exact lexical name matching only. This does not fill or verify planned video slots, "
                "prove full topic coverage, measure learner mastery, or indicate model training."
            ),
            "learner_mastery_measured": False,
            "model_weights_updated": False,
        }

    def export_approved_training_jsonl(
        self,
        output_path: str,
        *,
        language: str,
        dataset_version: str,
    ) -> dict[str, Any]:
        """Export only accepted, rights-approved records with complete provenance."""
        if language not in {"tr", "en", "mixed"}:
            raise VideoKnowledgeStoreError("language must be tr, en, or mixed")
        if (
            not isinstance(dataset_version, str) or not dataset_version.strip()
            or len(dataset_version) > 100
            or dataset_version.strip().lower() in {"main", "latest", "not pinned", "unknown", "n/a"}
        ):
            raise VideoKnowledgeStoreError("dataset_version must be a fixed, named version")
        relative = Path(output_path)
        if relative.is_absolute() or any(part in {"..", ""} for part in relative.parts):
            raise VideoKnowledgeStoreError("Export path must stay inside the workspace")
        destination = (self.root / relative).resolve(strict=False)
        try:
            destination.relative_to(self.root)
        except ValueError as exc:
            raise VideoKnowledgeStoreError("Export path escapes the workspace") from exc
        cursor = self.root
        for part in relative.parts[:-1]:
            cursor = cursor / part
            if cursor.is_symlink():
                raise VideoKnowledgeStoreError("Symbolic links are not allowed in export paths")
        if destination.exists() and (destination.is_symlink() or not destination.is_file()):
            raise VideoKnowledgeStoreError("Export destination must be a regular file")

        connection = self._connect()
        try:
            rows = connection.execute(
                """SELECT record_id, domain, source_id, source_ref, timestamp_seconds,
                          title, summary, search_text, content_json, review_status,
                          approved_for_training
                   FROM knowledge_records
                   WHERE review_status = 'accepted' AND approved_for_training = 1
                   ORDER BY source_id, timestamp_seconds, record_id"""
            ).fetchall()
        finally:
            connection.close()

        lines = []
        skipped = 0
        for row in rows:
            content = json.loads(row["content_json"])
            rights = content.get("training_rights_review")
            review = content.get("review")
            if (
                not isinstance(rights, dict) or rights.get("human_verified") is not True
                or not isinstance(review, dict) or review.get("decision") != "accepted"
                or not isinstance(rights.get("license_name"), str)
                or not rights["license_name"].strip()
                or not isinstance(rights.get("license_url"), str)
                or not isinstance(rights.get("permission_basis"), str)
                or not isinstance(rights.get("reviewer"), str)
                or not isinstance(rights.get("review_date"), str)
                or content.get("upstream_sources_reviewed") is not True
            ):
                skipped += 1
                continue
            text_parts = [
                row["title"].strip(),
                row["summary"].strip(),
                row["search_text"].strip(),
            ]
            lesson_text = "\n".join(part for part in text_parts if part)
            if not lesson_text:
                skipped += 1
                continue
            source_ref = row["source_ref"]
            if isinstance(source_ref, str) and source_ref.startswith("https://"):
                source_url = source_ref
                source_kind = "remote_video"
            elif isinstance(source_ref, str) and source_ref.startswith("local://audio/"):
                source_url = source_ref
                source_kind = "local_audio"
            else:
                source_url = "local://video/" + hashlib.sha256(
                    row["source_id"].encode("utf-8")
                ).hexdigest()
                source_kind = "local_video"
            record = {
                "text": lesson_text,
                "language": language,
                "source": row["title"],
                "source_url": source_url,
                "source_kind": source_kind,
                "source_id": row["source_id"],
                "source_ref": source_ref,
                "record_id": row["record_id"],
                "domain": row["domain"],
                "timestamp_seconds": row["timestamp_seconds"],
                "dataset_version": dataset_version.strip(),
                "license": rights["license_name"].strip(),
                "license_url": rights["license_url"].strip(),
                "training_permission_basis": rights["permission_basis"].strip(),
                "reviewed_by": rights["reviewer"].strip(),
                "review_date": rights["review_date"].strip(),
                "decision": "approved",
                "upstream_sources_reviewed": True,
                "approved_for_training": True,
            }
            lines.append(json.dumps(record, ensure_ascii=False, sort_keys=True))
        if not lines:
            raise VideoKnowledgeStoreError(
                "No fully reviewed and rights-approved video records are eligible for export"
            )
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".tmp")
        if temporary.exists() or temporary.is_symlink():
            raise VideoKnowledgeStoreError("Temporary export path already exists")
        try:
            temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
            os.replace(temporary, destination)
        finally:
            if temporary.exists():
                temporary.unlink()
        return {
            "status": "exported",
            "output_path": str(relative),
            "exported_records": len(lines),
            "skipped_incomplete_approval_records": skipped,
            "source_count": len({json.loads(line)["source_url"] for line in lines}),
            "model_weights_updated": False,
        }

    def stats(self) -> dict[str, Any]:
        connection = self._connect()
        try:
            domain_rows = connection.execute(
                "SELECT domain, COUNT(*) AS count FROM knowledge_records GROUP BY domain"
            ).fetchall()
            status_rows = connection.execute(
                "SELECT review_status, COUNT(*) AS count FROM knowledge_records GROUP BY review_status"
            ).fetchall()
            total = connection.execute("SELECT COUNT(*) FROM knowledge_records").fetchone()[0]
            statuses = {row["review_status"]: row["count"] for row in status_rows}
            return {
                "total_records": total,
                "by_domain": {row["domain"]: row["count"] for row in domain_rows},
                "by_review_status": statuses,
                "pending_review": statuses.get("pending", 0),
                "accepted": statuses.get("accepted", 0),
                "rejected": statuses.get("rejected", 0),
                "needs_correction": statuses.get("needs_correction", 0),
                "approved_for_training": connection.execute(
                    "SELECT COUNT(*) FROM knowledge_records WHERE approved_for_training = 1"
                ).fetchone()[0],
                "model_weights_updated": False,
                "storage": "workspace_sqlite",
            }
        finally:
            connection.close()

    def register(self, registry: ToolRegistry) -> None:
        registry.register(ToolSpec(
            "video.knowledge_export_training",
            lambda args: self.export_approved_training_jsonl(
                args["output_path"],
                language=args["language"],
                dataset_version=args["dataset_version"],
            ),
            PermissionTier.WORKSPACE,
            "Export only accepted, human-rights-approved video knowledge records into provenance-preserving JSONL for dataset preparation.",
            argument_types={"output_path": str, "language": str, "dataset_version": str},
            required_arguments=("output_path", "language", "dataset_version"),
            max_argument_bytes=4096,
            max_result_bytes=16384,
        ))
        registry.register(ToolSpec(
            "video.knowledge_search",
            lambda args: self.search(
                args["query"], domain=args.get("domain"), limit=args.get("limit", 10)
            ),
            PermissionTier.READ_ONLY,
            "Search the persistent evidence-linked Blender and programming video knowledge library.",
            argument_types={"query": str, "domain": str, "limit": int},
            required_arguments=("query",),
            max_argument_bytes=4096,
            max_result_bytes=1_048_576,
        ))
        registry.register(ToolSpec(
            "video.knowledge_related",
            lambda args: self.related(
                args["query"], domain=args.get("domain"), limit=args.get("limit", 10),
                include_pending=args.get("include_pending", True),
                allow_cross_domain=args.get("allow_cross_domain", False),
            ),
            PermissionTier.READ_ONLY,
            "Find evidence-linked knowledge records sharing source-derived terms; results are review hints, not semantic conclusions.",
            argument_types={"query": str, "domain": str, "limit": int, "include_pending": bool, "allow_cross_domain": bool},
            required_arguments=("query",),
            max_argument_bytes=4096,
            max_result_bytes=1_048_576,
        ))
        registry.register(ToolSpec(
            "video.knowledge_compare",
            lambda args: self.compare(
                args["query"], domain=args.get("domain"), limit=args.get("limit", 10),
                include_pending=args.get("include_pending", True),
            ),
            PermissionTier.READ_ONLY,
            "Compare explicitly observed same-field values across relevant sources and return human-review candidates, never automatic contradiction verdicts.",
            argument_types={"query": str, "domain": str, "limit": int, "include_pending": bool},
            required_arguments=("query",),
            max_argument_bytes=4096,
            max_result_bytes=1_048_576,
        ))
        registry.register(ToolSpec(
            "video.knowledge_lesson_draft",
            lambda args: self.draft_lesson(
                args["query"], domain=args["domain"], limit=args.get("limit", 20),
                include_pending=args.get("include_pending", False),
            ),
            PermissionTier.READ_ONLY,
            "Compose a source-cited draft lesson from accepted knowledge records in one domain; no facts, prerequisites, exercises, or training approval are invented.",
            argument_types={"query": str, "domain": str, "limit": int, "include_pending": bool},
            required_arguments=("query", "domain"),
            max_argument_bytes=4096,
            max_result_bytes=1_048_576,
        ))
        registry.register(ToolSpec(
            "video.knowledge_review_queue",
            lambda args: self.review_queue(
                domain=args.get("domain"), limit=args.get("limit", 25)
            ),
            PermissionTier.READ_ONLY,
            "List pending evidence-linked video knowledge records for human review; this tool cannot approve training.",
            argument_types={"domain": str, "limit": int},
            required_arguments=(),
            max_argument_bytes=2048,
            max_result_bytes=1_048_576,
        ))
        registry.register(ToolSpec(
            "video.knowledge_topic_progress",
            lambda args: self.topic_progress(
                args["query"], domain=args["domain"],
                include_pending=args.get("include_pending", False),
                limit=args.get("limit", 100),
            ),
            PermissionTier.READ_ONLY,
            "Report topic-matched source and evidence coverage in one domain; never infer learner mastery or model training.",
            argument_types={"query": str, "domain": str, "include_pending": bool, "limit": int},
            required_arguments=("query", "domain"),
            max_argument_bytes=4096,
            max_result_bytes=1_048_576,
        ))
        registry.register(ToolSpec(
            "video.knowledge_curriculum_map",
            lambda args: self.curriculum_coverage(
                include_pending=args.get("include_pending", False),
                limit_per_track=args.get("limit_per_track", 100),
            ),
            PermissionTier.READ_ONLY,
            "Map stored source knowledge to the 150-language and Blender curriculum; not mastery or video-slot completion.",
            argument_types={"include_pending": bool, "limit_per_track": int},
            required_arguments=(),
            max_argument_bytes=2048,
            max_result_bytes=1_048_576,
        ))
        registry.register(ToolSpec(
            "video.knowledge_stats",
            lambda _args: self.stats(),
            PermissionTier.READ_ONLY,
            "Return counts for the persistent video knowledge library and its review status.",
            argument_types={},
            required_arguments=(),
            max_argument_bytes=1024,
            max_result_bytes=16384,
        ))

    
def main() -> int:
    """Interactive local review; record mutation is intentionally not an Agent tool."""
    parser = argparse.ArgumentParser(
        description="Review ARIA video knowledge records in the selected workspace."
    )
    parser.add_argument("--workspace", default=".", help="ARIA workspace directory")
    args = parser.parse_args()
    store = VideoKnowledgeStore(args.workspace)
    queue = store.review_queue(limit=25)
    if not queue["items"]:
        print("İncelenecek bekleyen kayıt yok.")
        print(json.dumps(store.stats(), ensure_ascii=False, indent=2))
        return 0

    print(f"Bekleyen kayıt: {queue['pending_total']} (ilk {queue['count']} gösteriliyor)")
    for item in queue["items"]:
        print()\n        print("=" * 72)
        print(f"ID: {item['record_id']}")
        print(f"Alan: {item['domain']} | Kaynak: {item['source_ref']}")
        print(f"Zaman: {item['timestamp_seconds']} sn")
        print(f"Başlık: {item['title']}")
        print(f"Özet: {item['summary']}")
        print(f"Kanıt: {json.dumps(item['evidence'], ensure_ascii=False)}")
        decision = input("Karar [a=kabul / r=ret / d=düzeltme gerekli / Enter=atla / q=çık]: ").strip().lower()
        if decision == "q":
            break
        mapping = {"a": "accepted", "r": "rejected", "d": "needs_correction"}
        if not decision:
            continue
        if decision not in mapping:
            print("Geçersiz seçim; kayıt değişmedi.")
            continue
        typed_id = input("Onay için yukarıdaki 64 karakterli kayıt ID'sini aynen yaz: ").strip()
        if typed_id != item["record_id"]:
            print("ID eşleşmedi; kayıt değişmedi.")
            continue
        note = input("İnceleme notu (isteğe bağlı): ")
        try:
            result = store.review_record(
                item["record_id"],
                decision=mapping[decision],
                confirmation=typed_id,
                reviewer_note=note,
            )
            print(json.dumps(result, ensure_ascii=False))
        except VideoKnowledgeStoreError as exc:
            print(f"Kayıt güncellenmedi: {exc}")
    print(json.dumps(store.stats(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
