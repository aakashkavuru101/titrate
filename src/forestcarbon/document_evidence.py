"""Extract native, positioned PDF text for a local evidence review."""

import hashlib
import unicodedata
from importlib.metadata import version
from io import BytesIO

from .contracts import Source
from .pipeline import load_document, source_record, write_json


def extract_page(page, *, vertical):
    options = {"line_dir": "rtl", "char_dir": "ttb"} if vertical else {}
    spans = [
        {
            "text": word["text"],
            "normalized_text": unicodedata.normalize("NFKC", word["text"]),
            "bbox": [word[key] for key in ("x0", "top", "x1", "bottom")],
            "direction": word["direction"],
        }
        for word in page.extract_words(expand_ligatures=False, **options)
    ]
    status = "native_text" if spans else "ocr_candidate" if page.images else "no_embedded_text"
    return {
        "page": page.page_number,
        "bbox": list(page.bbox),
        "rotation": page.rotation,
        "reading_order": "vertical" if vertical else "horizontal",
        "status": status,
        "spans": spans,
    }


def extract_document(path, source_path, output, *, pages=None, vertical_pages=()):
    """Return the output path after decoding verified input bytes without OCR."""
    if path.suffix.lower() != ".pdf" or output.suffix.lower() != ".json":
        raise ValueError("document evidence requires a .pdf input and a .json output")
    source = Source.model_validate(load_document(source_path))
    if (
        source.rights not in {"approved", "synthetic"}
        or "document_review" not in source.allowed_uses
    ):
        raise ValueError("source is not authorized for document review")
    if source.filename != path.name:
        raise ValueError("PDF filename does not match its source record")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != source.sha256:
        raise ValueError("PDF checksum mismatch")

    try:
        import pdfplumber
        from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException
    except ModuleNotFoundError as error:
        if error.name != "pdfplumber":
            raise
        raise ValueError(
            "install Titrate with the documents extra to extract PDF evidence"
        ) from error

    try:
        with BytesIO(payload) as stream, pdfplumber.open(stream) as document:
            if not document.doc.is_extractable:
                raise ValueError("PDF permissions do not allow text extraction")
            page_count = len(document.pages)
            selected = set(pages) if pages else set(range(1, page_count + 1))
            vertical = set(vertical_pages)
            if not selected or min(selected) < 1 or max(selected) > page_count:
                raise ValueError("selected PDF pages are outside the document page range")
            if vertical - selected:
                raise ValueError("vertical pages must also be selected for extraction")
            results = []
            for number in sorted(selected):
                page = document.pages[number - 1]
                results.append(extract_page(page, vertical=number in vertical))
                page.close()
    except (MalformedPDFException, PdfminerException) as error:
        raise ValueError("PDF could not be opened or decoded") from error

    report = {
        "schema_version": 1,
        "source": source_record(source),
        "review_status": "unreviewed",
        "method": {"name": "pdfplumber", "version": version("pdfplumber"), "mode": "native_pdf"},
        "coordinate_system": "pdf_points_x0_top_x1_bottom",
        "normalization": "NFKC",
        "page_count": page_count,
        "pages": results,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, report)
    return output
