"""Publish a human-reviewed video lesson note into ARIA's private RAG library.

This sends only a short approved note and provenance metadata, never the video,
audio, captions, or model weights. Edit the saved lesson JSON after checking
the claims and rights, then mark every approval field explicitly.
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

RIGHTS = {"owned", "public_domain", "license_permits_derived_notes"}
REQUIRED = (
    "source_id", "title", "note", "license", "attribution",
    "rights_basis", "review_status", "approved_for_rag", "human_reviewed",
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviewed-note", type=Path, required=True)
    args = parser.parse_args()

    api_url = os.environ.get("ARIA_API_URL", "").strip()
    token = os.environ.get("ARIA_API_TOKEN", "").strip()
    if not api_url.startswith("https://") or not token:
        parser.error("Set ARIA_API_URL (HTTPS) and ARIA_API_TOKEN in the environment.")

    try:
        document = json.loads(args.reviewed_note.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        parser.error(f"Could not read reviewed-note JSON: {exc}")
    if not isinstance(document, dict):
        parser.error("Reviewed note must be a JSON object.")
    missing = [key for key in REQUIRED if key not in document]
    if missing:
        parser.error("Missing review fields: " + ", ".join(missing))
    if document["review_status"] != "approved" or document["approved_for_rag"] is not True:
        parser.error("Review the lesson, then explicitly set review_status='approved' and approved_for_rag=true.")
    if document["human_reviewed"] is not True:
        parser.error("Set human_reviewed=true only after checking the lesson against the video.")
    if document["rights_basis"] not in RIGHTS:
        parser.error("Confirm owned, public_domain, or license_permits_derived_notes rights.")
    if not isinstance(document["note"], str) or not document["note"].strip():
        parser.error("note must contain the edited, reviewed lesson text.")
    if len(document["note"]) > 7_000:
        parser.error("Keep the reviewed note under 7,000 characters; split long lessons manually.")
    if not isinstance(document["source_id"], str) or not document["source_id"].startswith("video-"):
        parser.error("source_id must come from the analysis output.")
    if document["rights_basis"] == "license_permits_derived_notes" and not document.get("license_url"):
        parser.error("A license_url is required for license-based approval.")
    for field in ("license_url", "source_url"):
        value = document.get(field)
        if value and (not isinstance(value, str) or not value.startswith("https://")):
            parser.error(f"{field} must use HTTPS.")

    payload = {key: document[key] for key in (
        "source_id", "title", "note", "license", "attribution",
        "rights_basis", "review_status", "approved_for_rag", "human_reviewed",
    )}
    if document.get("license_url"):
        payload["license_url"] = document["license_url"]
    if document.get("source_url"):
        payload["source_url"] = document["source_url"]
    if document.get("timestamp_range"):
        payload["timestamp_range"] = document["timestamp_range"]
    request = urllib.request.Request(
        api_url.rstrip("/") + "/api/learn/reviewed-video-note",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json; charset=utf-8",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"ARIA API returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Could not reach the ARIA API: {exc.reason}") from exc
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("Saved to private retrieval search. ARIA's model weights were not trained.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
