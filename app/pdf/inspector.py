from collections import Counter
from dataclasses import dataclass, field
import re

from app.converters.registry import get_converter_for_font, normalize_font_name
from app.db.models import PageRoute

_KANNADA_UNICODE_START = 0x0C80
_KANNADA_UNICODE_END = 0x0CFF

# Sequences that are invalid in normalized Unicode Kannada and indicate a broken
# /ToUnicode CMap emitting visual glyph order (e.g. "ಿೀ", "ೆೀ", "ೊೀ", "ೆೈ", "್ು", "್್").
_INVALID_KANNADA_SEQ_RE = re.compile(
    r"[\u0cbe-\u0ccc][\u0cbe-\u0ccc]"  # Consecutive dependent vowel signs
    r"|\u0ccd[\u0cbe-\u0ccc\u0ccd]"     # Virama followed by dependent vowel sign or virama
    r"|[\u0c85-\u0c94][\u0cbe-\u0ccc]"  # Independent vowel followed by dependent vowel sign
)
_GARBLED_MIN_KANNADA_CHARS = 20
_GARBLED_MIN_INVALID_HITS = 2
_GARBLED_MIN_INVALID_RATIO = 0.005

# Distinctive BRH/Nudi WinAnsi syllable patterns that do not appear in normal Latin/English
# prose (e.g. "azÀA§gÀ", "PÉ.¦.", "¥ÀÇtð", "¸ÀA¸ÀÌøw"). Allows converting Nudi/Baraha PDFs
# even when the embedded font name is renamed or lacks "BRH"/"Nudi".
_BRH_NUDI_MARKER_RE = re.compile(
    r"[A-Za-z§¨ª£¥±µ¸º¼¬«©¦¤¢¯°²¶¹»½][ÀÁÂÃÄÅÆÇÈÉÊËïðø]"
    r"|[§¨ª£¥±µ¸º¼¬«©¦¤¢¯°²¶¹»½][sÌÎÑÒÓÔÕÖ×ØÚÛÜÝÞßàâãäåæçèéëìíî]"
    r"|[ÀÁÄÅÉ][ÌÎÑÒÓÔÕÖ×ØÚÛÜÝÞßàâãäåæçèéëìíî]"
)
_BRH_NUDI_MIN_HITS = 2
_BRH_NUDI_MIN_RATIO = 0.08


@dataclass
class TextSpan:
    text: str
    font: str
    size: float
    bbox: tuple[float, float, float, float]
    line_no: int
    block_no: int
    is_legacy: bool


@dataclass
class InspectedPage:
    page_number: int
    width: float
    height: float
    route: PageRoute
    spans: list[TextSpan] = field(default_factory=list)
    font_counts: Counter[str] = field(default_factory=Counter)
    has_garbled_unicode: bool = False
    auto_detected_legacy_fonts: set[str] = field(default_factory=set)


def contains_kannada_unicode(text: str) -> bool:
    return any(_KANNADA_UNICODE_START <= ord(ch) <= _KANNADA_UNICODE_END for ch in text)


def count_invalid_kannada_sequences(text: str) -> tuple[int, int]:
    """Return (invalid_sequence_count, total_kannada_char_count) for a text sample."""
    kannada_chars = sum(
        1 for ch in text if _KANNADA_UNICODE_START <= ord(ch) <= _KANNADA_UNICODE_END
    )
    if kannada_chars == 0:
        return 0, 0
    invalid_hits = len(_INVALID_KANNADA_SEQ_RE.findall(text))
    return invalid_hits, kannada_chars


def is_garbled_kannada_unicode(text: str) -> bool:
    """Detect Kannada Unicode extracted from a PDF with a broken /ToUnicode CMap."""
    invalid_hits, kannada_chars = count_invalid_kannada_sequences(text)
    if kannada_chars < _GARBLED_MIN_KANNADA_CHARS or invalid_hits < _GARBLED_MIN_INVALID_HITS:
        return False
    return (invalid_hits / kannada_chars) >= _GARBLED_MIN_INVALID_RATIO


def is_legacy_brh_nudi_text(text: str) -> bool:
    """Detect raw BRH/Nudi WinAnsi Kannada text even when font name is unrecognized."""
    if contains_kannada_unicode(text):
        return False
    hits = len(_BRH_NUDI_MARKER_RE.findall(text))
    non_ws = sum(1 for ch in text if not ch.isspace())
    if non_ws == 0 or hits < _BRH_NUDI_MIN_HITS:
        return False
    return (hits / non_ws) >= _BRH_NUDI_MIN_RATIO


def _extract_page_dict(page) -> dict:
    try:
        import fitz

        flags = fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_PRESERVE_LIGATURES
        return page.get_text("dict", flags=flags)
    except (ImportError, TypeError):
        return page.get_text("dict")


def inspect_page(
    page,
    page_number: int,
    *,
    min_char_threshold: int = 15,
    forced_ocr_fonts: set[str] | None = None,
    forced_legacy_fonts: set[str] | None = None,
) -> InspectedPage:
    """Inspect a PyMuPDF page and classify it as legacy, Unicode, mixed, or OCR."""
    page_dict = _extract_page_dict(page)
    spans: list[TextSpan] = []
    font_counts: Counter[str] = Counter()
    unicode_kannada_fonts: set[str] = set()
    auto_detected_legacy_fonts: set[str] = set()
    unicode_parts: list[str] = []
    total_non_ws_chars = 0
    has_legacy = False
    has_unicode = False

    for b_idx, block in enumerate(page_dict.get("blocks", [])):
        if block.get("type") != 0:  # Ignore image/drawing blocks
            continue
        for l_idx, line in enumerate(block.get("lines", [])):
            last_x1: float | None = None
            for raw_span in line.get("spans", []):
                text = raw_span.get("text", "")
                if not text:
                    continue
                stripped_len = len(text.strip())
                total_non_ws_chars += stripped_len

                font_name = normalize_font_name(raw_span.get("font", "Unknown"))
                if stripped_len:
                    font_counts[font_name] += stripped_len

                is_legacy = get_converter_for_font(font_name) is not None
                if not is_legacy and stripped_len:
                    if forced_legacy_fonts and font_name in forced_legacy_fonts:
                        is_legacy = True
                    elif is_legacy_brh_nudi_text(text):
                        is_legacy = True
                        auto_detected_legacy_fonts.add(font_name)
                if is_legacy and stripped_len:
                    has_legacy = True
                elif contains_kannada_unicode(text):
                    has_unicode = True
                    unicode_kannada_fonts.add(font_name)
                    unicode_parts.append(text)

                bbox = tuple(float(v) for v in raw_span.get("bbox", (0.0, 0.0, 0.0, 0.0)))
                size = float(raw_span.get("size", 11.0))

                # Preserve visual word gaps between separate spans on the same PDF line
                if (
                    last_x1 is not None
                    and spans
                    and spans[-1].block_no == b_idx
                    and spans[-1].line_no == l_idx
                    and (bbox[0] - last_x1) > max(size * 0.22, 1.8)
                    and not spans[-1].text.endswith((" ", "\t", "\n"))
                    and not text.startswith((" ", "\t", "\n"))
                ):
                    spans[-1].text += " "

                spans.append(
                    TextSpan(
                        text=text,
                        font=font_name,
                        size=size,
                        bbox=(bbox[0], bbox[1], bbox[2], bbox[3]),
                        line_no=l_idx,
                        block_no=b_idx,
                        is_legacy=is_legacy,
                    )
                )
                last_x1 = bbox[2]

    has_garbled_unicode = False
    if has_unicode and not has_legacy:
        has_garbled_unicode = is_garbled_kannada_unicode(" ".join(unicode_parts))

    uses_forced_ocr_font = bool(
        forced_ocr_fonts and unicode_kannada_fonts and (unicode_kannada_fonts & forced_ocr_fonts)
    )

    has_images = len(page.get_images(full=False)) > 0
    if total_non_ws_chars < min_char_threshold and has_images:
        route = PageRoute.OCR
    elif total_non_ws_chars == 0:
        route = PageRoute.OCR if has_images else PageRoute.UNICODE_PASSTHROUGH
    elif has_garbled_unicode or (has_unicode and not has_legacy and uses_forced_ocr_font):
        route = PageRoute.OCR
    elif has_legacy and has_unicode:
        route = PageRoute.MIXED
    elif has_legacy:
        route = PageRoute.LEGACY_MAP
    else:
        route = PageRoute.UNICODE_PASSTHROUGH

    rect = page.rect
    return InspectedPage(
        page_number=page_number,
        width=float(rect.width),
        height=float(rect.height),
        route=route,
        spans=spans,
        font_counts=font_counts,
        has_garbled_unicode=has_garbled_unicode,
        auto_detected_legacy_fonts=auto_detected_legacy_fonts,
    )
