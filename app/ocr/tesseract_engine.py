from dataclasses import dataclass
import unicodedata

from app.ocr.preprocessor import preprocess_for_kannada_ocr
from app.ocr.renderer import render_page_to_rgb_array


@dataclass
class OCRPageResult:
    text: str
    mean_confidence: float


def run_kannada_ocr_on_page(
    page, *, dpi: int = 300, low_memory: bool = False
) -> OCRPageResult:
    """Run Tesseract Kannada OCR on a single scanned or unreadable PDF page."""
    try:
        from PIL import Image
        import pytesseract
    except ImportError as exc:
        raise RuntimeError(
            "pytesseract and Pillow are required for OCR fallback."
        ) from exc

    rgb = render_page_to_rgb_array(page, dpi=dpi)
    processed = preprocess_for_kannada_ocr(rgb, low_memory=low_memory)
    pil_img = Image.fromarray(processed)

    config = "--oem 1 --psm 6"
    data = pytesseract.image_to_data(
        pil_img, lang="kan", config=config, output_type=pytesseract.Output.DICT
    )
    raw_text = pytesseract.image_to_string(pil_img, lang="kan", config=config)

    confidences = [
        float(c) for c in data.get("conf", []) if str(c).lstrip("-").isdigit() and int(c) >= 0
    ]
    mean_conf = round(sum(confidences) / len(confidences), 2) if confidences else 0.0

    return OCRPageResult(
        text=unicodedata.normalize("NFC", raw_text).strip(),
        mean_confidence=mean_conf,
    )
