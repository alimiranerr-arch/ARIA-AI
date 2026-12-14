"""Send only the two rights-reviewed library PDFs to the ARIA D1 learning API.

The script extracts text locally and sends bounded chunks over HTTPS. It never
uploads or stores the original PDF file. Dixon's file requires an explicit
check that the PDF contains only the original 1891 text, not later additions.
"""
from __future__ import annotations

import argparse
from io import BytesIO
import json
import hashlib
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Iterator

APPROVED_PDFS = {
    "open-logic-project": Path("ARIA FELSEFE") / "open-logic-complete.pdf",
    "dixon-idiomatic-english-1891": (
        Path("ARIA EDEBİYAT VE İMLA")
        / "Dictionary_of_idiomatic_English_phrases_(IA_dictionaryofidio00dixorich).pdf"
    ),
}
CHUNK_CHARS = 5_500
OVERLAP_CHARS = 400
BATCH_SIZE = 10
MAX_APPROVED_PDF_BYTES = 25_000_000


def chunks_for_page(text: str) -> Iterator[str]:
    text = re.sub(r"\s+", " ", text).strip()
    start = 0
    while start < len(text):
        end = min(start + CHUNK_CHARS, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start + CHUNK_CHARS // 2, end)
            if boundary > start:
                end = boundary
        piece = text[start:end].strip()
        if piece:
            yield piece
        if end >= len(text):
            break
        start = max(end - OVERLAP_CHARS, start + 1)


def post_batch(api_url: str, token: str, source_id: str, source_sha256: str, chunks: list[dict]) -> dict:
    payload = json.dumps(
        {"source_id": source_id, "source_sha256": source_sha256, "chunks": chunks},
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        api_url.rstrip("/") + "/api/learn/approved",
        data=payload,
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json; charset=utf-8",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Learning API returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach the learning API: {exc.reason}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library-root", type=Path, required=True)
    parser.add_argument("--source-id", choices=sorted(APPROVED_PDFS), required=True)
    parser.add_argument(
        "--confirm-original-1891-only",
        action="store_true",
        help="Required for Dixon: confirm the PDF contains only the original 1891 text.",
    )
    args = parser.parse_args()

    api_url = os.environ.get("ARIA_API_URL", "").strip()
    token = os.environ.get("ARIA_API_TOKEN", "").strip()
    if not api_url.startswith("https://") or not token:
        parser.error("Set ARIA_API_URL (HTTPS) and ARIA_API_TOKEN in the environment.")
    if args.source_id == "dixon-idiomatic-english-1891" and not args.confirm_original_1891_only:
        parser.error("Review the PDF and pass --confirm-original-1891-only before sending Dixon.")

    root = args.library_root.resolve(strict=True)
    relative_path = APPROVED_PDFS[args.source_id]
    pdf_path = (root / relative_path).resolve(strict=True)
    try:
        pdf_path.relative_to(root)
    except ValueError:
        parser.error("PDF path must remain inside --library-root.")
    if not pdf_path.is_file() or pdf_path.suffix.lower() != ".pdf":
        parser.error(f"Expected an existing PDF at {relative_path}")

    try:
        from pypdf import PdfReader
    except ImportError:
        parser.error("Install the local PDF reader first: python -m pip install pypdf")

    # Hash and parse the same in-memory bytes so a file replacement between
    # approval checking and PDF extraction cannot change the uploaded text.
    with pdf_path.open("rb") as pdf_file:
        pdf_bytes = pdf_file.read(MAX_APPROVED_PDF_BYTES + 1)
    if len(pdf_bytes) > MAX_APPROVED_PDF_BYTES:
        parser.error("PDF exceeds the 25 MB safety limit.")
    digest = hashlib.sha256(pdf_bytes).hexdigest()
    expected_digest = {
        "open-logic-project": "38f20e4c52d73caee24a0ab7e7d87cded3d26457ad45c64df3a4bc3a1c414805",
        "dixon-idiomatic-english-1891": "6f3474492ac87ae9a8a07a4591b792c37a3abcaf3ba43fa39dcf7769f3676da7",
    }[args.source_id]
    if digest != expected_digest:
        parser.error(
            "This PDF's SHA-256 does not match the locally rights-reviewed copy. "
            "Do not upload it until the new file is reviewed for rights."
        )

    reader = PdfReader(BytesIO(pdf_bytes), strict=False)
    prepared: list[dict] = []
    pages_with_text = 0
    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if not text.strip():
            continue
        pages_with_text += 1
        for part_number, piece in enumerate(chunks_for_page(text), start=1):
            prepared.append({
                "id": f"p{page_number:05d}-c{part_number:03d}",
                "page": str(page_number),
                "text": piece,
            })

    if not prepared:
        parser.error("No selectable PDF text was found. OCR the authorized file locally first.")
    missing_pages = len(reader.pages) - pages_with_text
    if missing_pages:
        print(
            f"Notice: {missing_pages} of {len(reader.pages)} pages had no extractable text "
            "and will not be sent.",
            file=sys.stderr,
        )

    sent = 0
    for offset in range(0, len(prepared), BATCH_SIZE):
        batch = prepared[offset:offset + BATCH_SIZE]
        result = post_batch(api_url, token, args.source_id, digest, batch)
        sent += int(result.get("stored_chunks", 0))
        print(f"Stored {sent}/{len(prepared)} chunks")

    print(
        f"Finished: {sent} text chunks from {pdf_path.name}. "
        "The PDF itself was not uploaded; this is retrieval indexing, not model training."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
