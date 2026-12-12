"""Export human-review-only benchmark task candidates from accepted video knowledge.

Candidates are deliberately not valid benchmark cases: a human must author the
actual task, expected answer/rubric, and approval after checking the source.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DOMAINS = {"programming", "blender"}
MAX_CANDIDATES = 5000


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def export_candidates(database: Path, output: Path, *, domain: str | None = None) -> dict[str, Any]:
    database = database.resolve(strict=True)
    if not database.is_file():
        raise ValueError("Knowledge database must be a regular file")
    if domain is not None and domain not in DOMAINS:
        raise ValueError("Candidate domain must be programming or blender")
    if output.exists() and output.is_dir():
        raise ValueError("Output path must be a file")
    if output.resolve(strict=False) == database:
        raise ValueError("Output must not overwrite the knowledge database")
    output.parent.mkdir(parents=True, exist_ok=True)

    uri = database.as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        query = """
            SELECT record_id, domain, source_id, source_ref, event_index,
                   timestamp_seconds, title, summary, search_text, evidence_json,
                   content_json
            FROM knowledge_records
            WHERE review_status = 'accepted'
        """
        params: tuple[Any, ...] = ()
        if domain:
            query += " AND domain = ?"
            params = (domain,)
        query += " ORDER BY domain, source_id, timestamp_seconds, event_index LIMIT ?"
        rows = connection.execute(query, (*params, MAX_CANDIDATES + 1)).fetchall()
    finally:
        connection.close()

    if len(rows) > MAX_CANDIDATES:
        raise ValueError(f"More than {MAX_CANDIDATES} accepted records; narrow the domain or export in batches")

    candidates = []
    for row in rows:
        if row["domain"] not in DOMAINS or not row["summary"].strip():
            continue
        content = json.loads(row["content_json"])
        candidates.append({
            "candidate_id": row["record_id"],
            "domain": row["domain"],
            "skill": "source_observation_review",
            "source_title": row["title"],
            "source_observation": row["summary"],
            "source_id": row["source_id"],
            "source_ref": row["source_ref"],
            "timestamp_seconds": row["timestamp_seconds"],
            "event_index": row["event_index"],
            "evidence": json.loads(row["evidence_json"]),
            "observed_context": content.get("domain_context", {}),
            "review_status": "needs_review",
            "benchmark_approved": False,
            "human_review_checklist": [
                "Verify the observation against the cited source segment.",
                "Write a precise learner-facing prompt; do not assume this draft is a valid task.",
                "Author an answer key or rubric independently and check technical correctness.",
                "Choose a suitable grader and explicitly approve only after review.",
            ],
            "limitations": [
                "Candidate metadata only; not a benchmark case.",
                "No expected answer, rubric, or correctness claim was generated.",
                "No code was executed and no Blender project was evaluated.",
                "This export does not approve knowledge for model training.",
            ],
        })

    payload_hash = sha256(database)
    header = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "knowledge_database_sha256": payload_hash,
        "candidate_count": len(candidates),
        "domain_filter": domain,
        "status": "human_review_required",
        "benchmark_approved": False,
    }
    temporary = output.with_name(output.name + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps({"_manifest": header}, ensure_ascii=False) + "\n")
            for candidate in candidates:
                handle.write(json.dumps(candidate, ensure_ascii=False) + "\n")
        temporary.replace(output)
    finally:
        if temporary.exists():
            temporary.unlink()

    return header


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--domain", choices=sorted(DOMAINS))
    args = parser.parse_args()
    try:
        result = export_candidates(args.database, args.output, domain=args.domain)
    except (OSError, sqlite3.Error, ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Candidate export failed: {exc}") from exc
    print(f"Candidates: {result['candidate_count']}")
    print("Status: human review required; benchmark approval: false")
    print(f"Output: {args.output}")


if __name__ == "__main__":
    main()
