"""Bounded, review-first text extraction from PDF files.

PDF extraction is an intake step, not proof that ARIA learned the document.
OCR, image/diagram understanding, and table reconstruction are separate stages.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class PDFPage:
    page_number: int
    text: str


@dataclass(frozen=True)
class PDFDocument:
    source_name: str
    page_count: int
    title: str | None
    author: str | None
    pages: tuple[PDFPage, ...]

    @property
    def text(self) -> str:
        return "\n\n".join(page.text for page in self.pages)

    def to_review_record(self, *, source_url: str, license_name: str,
                          license_url: str, reviewed_by: str | None = None) -> dict[str, Any]:
        """Create a pending review record; never mark a PDF approved automatically."""
        return {
            "text": self.text,
            "source": self.source_name,
            "source_url": source_url,
            "license": license_name,
            "license_url": license_url,
            "decision": "pending",
            "approved_for_training": False,
            "upstream_sources_reviewed": False,
            "reviewed_by": reviewed_by,
            "page_count": self.page_count,
            "extraction_method": "pypdf-text",
        }


def extract_pdf_text(path: str | Path, *, max_file_bytes: int = 20_000_000,
                     max_pages: int = 300, max_chars: int = 2_000_000) -> PDFDocument:
    """Extract selectable text with strict resource limits.

    Raises ValueError for oversized, encrypted, malformed, or text-empty PDFs.
    The optional pypdf dependency is imported only when this function is called.
    """
    pdf_path = Path(path)
    if not pdf_path.is_file():
        raise ValueError("PDF path must point to an existing regular file")
    if pdf_path.is_symlink():
        raise ValueError("PDF path must not be a symlink")
    if pdf_path.stat().st_size <= 0 or pdf_path.stat().st_size > max_file_bytes:
        raise ValueError("PDF file size is outside the permitted limit")
    if max_pages < 1 or max_chars < 1:
        raise ValueError("Extraction limits must be positive")

    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("Install the optional PDF dependency with: pip install pypdf") from exc

    try:
        reader = PdfReader(str(pdf_path), strict=True)
        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not accepted by the intake pipeline")
        page_count = len(reader.pages)
        if page_count < 1 or page_count > max_pages:
            raise ValueError("PDF page count is outside the permitted limit")

        pages: list[PDFPage] = []
        total_chars = 0
        for index, page in enumerate(reader.pages, start=1):
            extracted = page.extract_text() or ""
            total_chars += len(extracted)
            if total_chars > max_chars:
                raise ValueError("Extracted PDF text exceeds the permitted character limit")
            pages.append(PDFPage(page_number=index, text=extracted.strip()))
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("PDF could not be parsed safely") from exc

    if not any(page.text for page in pages):
        raise ValueError(
            "No selectable text found. This may be a scanned PDF; OCR is not enabled."
        )

    metadata = reader.metadata
    title = str(metadata.title).strip() if metadata and metadata.title else None
    author = str(metadata.author).strip() if metadata and metadata.author else None
    return PDFDocument(
        source_name=pdf_path.name,
        page_count=page_count,
        title=title,
        author=author,
        pages=tuple(pages),
    )
