from pathlib import Path

from app.pdf.inspector import contains_kannada_unicode


def verify_output_pdf_unicode(pdf_path: Path) -> dict:
    """Re-extract text from generated PDF to confirm Unicode Kannada is selectable."""
    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("PyMuPDF (fitz) is required to validate output PDF.") from exc

    doc = fitz.open(str(pdf_path))
    try:
        page_count = doc.page_count
        sample_text = ""
        kannada_pages = 0
        for idx in range(min(page_count, 5)):
            txt = doc[idx].get_text("text")
            if contains_kannada_unicode(txt):
                kannada_pages += 1
            if not sample_text and txt.strip():
                sample_text = txt.strip()[:200]
        return {
            "page_count": page_count,
            "checked_pages": min(page_count, 5),
            "kannada_unicode_pages": kannada_pages,
            "sample_preview": sample_text,
        }
    finally:
        doc.close()
