import sys
import types

import pytest

from aria.pdf_ingestion import extract_pdf_text


class FakePage:
    def __init__(self, text):
        self._text = text

    def extract_text(self):
        return self._text


class FakeReader:
    def __init__(self, path, strict=True):
        self.is_encrypted = False
        self.pages = [FakePage("ARIA PDF sample")]
        self.metadata = types.SimpleNamespace(title="Sample", author="Reviewer")


def install_fake_pypdf(monkeypatch, reader=FakeReader):
    monkeypatch.setitem(sys.modules, "pypdf", types.SimpleNamespace(PdfReader=reader))


def test_extracts_selectable_text_and_keeps_training_unapproved(tmp_path, monkeypatch):
    install_fake_pypdf(monkeypatch)
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-fake")

    document = extract_pdf_text(pdf)
    assert document.text == "ARIA PDF sample"
    assert document.page_count == 1
    assert document.title == "Sample"

    record = document.to_review_record(
        source_url="https://example.org/sample.pdf",
        license_name="Pending review",
        license_url="https://example.org/license",
    )
    assert record["decision"] == "pending"
    assert record["approved_for_training"] is False
    assert record["upstream_sources_reviewed"] is False


def test_rejects_missing_file(tmp_path):
    with pytest.raises(ValueError, match="existing regular file"):
        extract_pdf_text(tmp_path / "missing.pdf")


def test_rejects_oversized_file(tmp_path, monkeypatch):
    pdf = tmp_path / "large.pdf"
    pdf.write_bytes(b"12345")
    with pytest.raises(ValueError, match="file size"):
        extract_pdf_text(pdf, max_file_bytes=4)


def test_rejects_encrypted_pdf(tmp_path, monkeypatch):
    class EncryptedReader(FakeReader):
        def __init__(self, path, strict=True):
            super().__init__(path, strict)
            self.is_encrypted = True

    install_fake_pypdf(monkeypatch, EncryptedReader)
    pdf = tmp_path / "locked.pdf"
    pdf.write_bytes(b"%PDF-fake")
    with pytest.raises(ValueError, match="Encrypted"):
        extract_pdf_text(pdf)


def test_rejects_scanned_or_text_empty_pdf(tmp_path, monkeypatch):
    class EmptyReader(FakeReader):
        def __init__(self, path, strict=True):
            self.is_encrypted = False
            self.pages = [FakePage("")]
            self.metadata = None

    install_fake_pypdf(monkeypatch, EmptyReader)
    pdf = tmp_path / "scan.pdf"
    pdf.write_bytes(b"%PDF-fake")
    with pytest.raises(ValueError, match="No selectable text"):
        extract_pdf_text(pdf)


def test_enforces_page_limit(tmp_path, monkeypatch):
    class ManyPagesReader(FakeReader):
        def __init__(self, path, strict=True):
            self.is_encrypted = False
            self.pages = [FakePage("page")] * 2
            self.metadata = None

    install_fake_pypdf(monkeypatch, ManyPagesReader)
    pdf = tmp_path / "many.pdf"
    pdf.write_bytes(b"%PDF-fake")
    with pytest.raises(ValueError, match="page count"):
        extract_pdf_text(pdf, max_pages=1)


def test_enforces_extracted_character_limit(tmp_path, monkeypatch):
    install_fake_pypdf(monkeypatch)
    pdf = tmp_path / "sample.pdf"
    pdf.write_bytes(b"%PDF-fake")
    with pytest.raises(ValueError, match="character limit"):
        extract_pdf_text(pdf, max_chars=3)
