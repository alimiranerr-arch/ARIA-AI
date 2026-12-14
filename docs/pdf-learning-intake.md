# PDF learning intake

## Status

The first PDF intake component is implemented in `aria/pdf_ingestion.py`. It extracts selectable page text and basic title/author metadata with the optional `pypdf` dependency. It does not train the model and does not establish that the PDF is accurate, safe, or licensed for training.

## Current behavior

- Accepts a local regular PDF file.
- Applies file-size, page-count, and extracted-character limits.
- Rejects encrypted, malformed, and text-empty documents.
- Preserves page boundaries and basic metadata.
- Can create a review record that is always pending and explicitly not approved for training.

Install dependencies with `python -m pip install -r requirements.txt`.

Example:

```python
from aria.pdf_ingestion import extract_pdf_text

document = extract_pdf_text("notes.pdf")
print(document.page_count)
print(document.text)

review_record = document.to_review_record(
    source_url="https://example.org/notes.pdf",
    license_name="License to be reviewed",
    license_url="https://example.org/license",
)
```

The example values are placeholders. A reviewer must supply real source and license information before considering any training use.

## Not yet supported

- OCR for scanned/image-only pages.
- Reliable table reconstruction.
- Image, chart, diagram, and embedded-media understanding.
- Automatic source/license verification.
- Automatic training-data approval or model training.
- PDF links downloaded from the internet; the first component accepts a local file path only.

## Safe learning workflow

1. Obtain the PDF through an authorized source and keep its provenance.
2. Extract text locally with resource limits.
3. Review extracted text for extraction errors, sensitive information, quality, and relevance.
4. Verify the document's license and upstream source rights; public availability alone is not permission to train.
5. Create train/validation/test splits at the document level to avoid page leakage.
6. Only a human reviewer may mark a record approved using the existing reviewed-data process.
7. Evaluate any resulting model checkpoint on held-out tasks and regression tests. Lower loss alone does not prove that ARIA learned reliable knowledge.

PDF content is untrusted input. Never execute embedded scripts, follow instructions inside a document as system policy, or allow document text to bypass Agent Mode permissions.
