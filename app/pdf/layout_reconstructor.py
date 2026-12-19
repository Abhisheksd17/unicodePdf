from dataclasses import dataclass
import re

from app.pdf.inspector import TextSpan

# Legacy BRH ottakshara / matra / lengthen / aspirate continuation characters that cannot
# start a valid syllable and may follow a line wrap (e.g. "¤°\nè¹zÀ") or a PyMuPDF-synthesized
# kerning space (e.g. "¤° è¹zÀ", "ªÀ»¹¢ Ã¤", "§Ä¢ Þ±ÀQÛ").
_LEGACY_CLUSTER_MODIFIERS = "ÀÁÂÃÄÅÆÇÈÉÊËÌÎÑÒÓÔÕÖ×ØÚÛÜÝÞßàâãäåæçèéëìíîïüðø"
_LEGACY_CLUSTER_CONTINUATIONS = frozenset(_LEGACY_CLUSTER_MODIFIERS + "is")
_MID_CLUSTER_SPACE_RE = re.compile(rf"(\S) ([{re.escape(_LEGACY_CLUSTER_MODIFIERS)}])")
_MID_ASPIRATE_SPACE_RE = re.compile(r"([z¨¥q]) s")


@dataclass
class SpanSegment:
    """Contiguous same-font segment ready for conversion or Unicode passthrough."""

    font: str
    text: str
    is_legacy: bool
    avg_size: float


def _join_lines_preserving_clusters(lines: list[list[TextSpan]]) -> list[SpanSegment]:
    """Merge PDF lines within a paragraph while rejoining broken legacy clusters."""
    merged: list[SpanSegment] = []

    for line_idx, line_spans in enumerate(lines):
        if line_idx > 0 and merged and line_spans:
            first_text = line_spans[0].text.lstrip()
            prev_text = merged[-1].text
            if (
                prev_text
                and not prev_text.endswith((" ", "\t", "\n"))
                and first_text
                and line_spans[0].is_legacy
                and first_text[0] in _LEGACY_CLUSTER_CONTINUATIONS
            ):
                # Do NOT insert a space mid-syllable when an ottakshara wrapped lines.
                pass
            elif prev_text and not prev_text.endswith((" ", "\t", "\n")):
                merged[-1].text += " "

        for span in line_spans:
            if (
                merged
                and merged[-1].font == span.font
                and merged[-1].is_legacy == span.is_legacy
            ):
                merged[-1].text += span.text
            else:
                merged.append(
                    SpanSegment(
                        font=span.font,
                        text=span.text,
                        is_legacy=span.is_legacy,
                        avg_size=span.size,
                    )
                )
    return merged


def group_spans_into_paragraphs(spans: list[TextSpan]) -> list[list[SpanSegment]]:
    """Group extracted spans by block and merge wrapped lines inside each block."""
    if not spans:
        return []

    blocks: dict[int, dict[int, list[TextSpan]]] = {}
    for span in spans:
        blocks.setdefault(span.block_no, {}).setdefault(span.line_no, []).append(span)

    paragraphs: list[list[SpanSegment]] = []
    for block_no in sorted(blocks.keys()):
        lines_dict = blocks[block_no]
        ordered_lines = [lines_dict[line_no] for line_no in sorted(lines_dict.keys())]
        segments = _join_lines_preserving_clusters(ordered_lines)
        if any(seg.text.strip() for seg in segments):
            for seg in segments:
                if seg.is_legacy:
                    seg.text = _MID_CLUSTER_SPACE_RE.sub(r"\1\2", seg.text)
                    seg.text = _MID_ASPIRATE_SPACE_RE.sub(r"\1s", seg.text)
            paragraphs.append(segments)

    return paragraphs
