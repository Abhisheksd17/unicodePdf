from collections import Counter
from dataclasses import dataclass, field

from app.converters.registry import get_converter_for_font, normalize_font_name
from app.db.models import PageRoute

_KANNADA_UNICODE_START = 0x0C80
_KANNADA_UNICODE_END = 0x0CFF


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


def contains_kannada_unicode(text: str) -> bool:
    return any(_KANNADA_UNICODE_START <= ord(ch) <= _KANNADA_UNICODE_END for ch in text)


def _extract_page_dict(page) -> dict:
    try:
        import fitz

        flags = fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_PRESERVE_LIGATURES
        return page.get_text("dict", flags=flags)
    except (ImportError, TypeError):
        return page.get_text("dict")


def inspect_page(page, page_number: int, *, min_char_threshold: int = 15) -> InspectedPage:
    """Inspect a PyMuPDF page and classify it as legacy, Unicode, mixed, or OCR."""
    page_dict = _extract_page_dict(page)
    spans: list[TextSpan] = []
    font_counts: Counter[str] = Counter()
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
                if is_legacy and stripped_len:
                    has_legacy = True
                elif contains_kannada_unicode(text):
                    has_unicode = True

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

    has_images = len(page.get_images(full=False)) > 0
    if total_non_ws_chars < min_char_threshold and has_images:
        route = PageRoute.OCR
    elif total_non_ws_chars == 0:
        route = PageRoute.OCR if has_images else PageRoute.UNICODE_PASSTHROUGH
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
    )
