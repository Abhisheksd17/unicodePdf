from dataclasses import dataclass
import re

from app.pdf.inspector import TextSpan

# Complete set of BRH dependent glyphs (matras, ottaksharas, arkavattu, mahaprana,
# anusvara/visarga, joiners, and post-base modifiers) that can NEVER begin a Kannada word.
_LEGACY_CLUSTER_CONTINUATIONS_STR = (
    "ÀÁÂÃÄÅÆÇÈÉÊËÌÍÎÏÑÒÓÔÕÖ×ØÚÛÜÝÞßàâãäåæçèéëìíîïðö÷øüAB"
)
LEGACY_CLUSTER_CONTINUATIONS = frozenset(_LEGACY_CLUSTER_CONTINUATIONS_STR)
_SPACE_BEFORE_CONTINUATION_RE = re.compile(
    r"[ \t]+(?=[" + re.escape(_LEGACY_CLUSTER_CONTINUATIONS_STR) + r"])"
)
_MID_ASPIRATE_SPACE_RE = re.compile(r"([z¨¥q])[ \t]+s")
_SENTENCE_END_PUNCT = frozenset(".!?,:;\"')")


@dataclass
class SpanSegment:
    """Contiguous same-font segment ready for conversion or Unicode passthrough."""

    font: str
    text: str
    is_legacy: bool
    avg_size: float


def _append_span(merged: list[SpanSegment], span: TextSpan, text: str) -> None:
    if not text:
        return
    if merged and merged[-1].font == span.font and merged[-1].is_legacy == span.is_legacy:
        merged[-1].text += text
    else:
        merged.append(
            SpanSegment(
                font=span.font,
                text=text,
                is_legacy=span.is_legacy,
                avg_size=span.size,
            )
        )


def _join_lines_preserving_clusters(lines: list[list[TextSpan]]) -> list[SpanSegment]:
    """Merge PDF lines within a paragraph while rejoining broken legacy clusters."""
    non_empty_lines: list[tuple[list[TextSpan], bool]] = []
    saw_ws_since_prev = False
    explicit_space_breaks = 0

    for raw_line in lines:
        if not any(sp.text.strip() for sp in raw_line):
            saw_ws_since_prev = True
            continue
        if non_empty_lines:
            prev_line = non_empty_lines[-1][0]
            if (
                saw_ws_since_prev
                or prev_line[-1].text.endswith((" ", "\t"))
                or raw_line[0].text.startswith((" ", "\t"))
            ):
                explicit_space_breaks += 1
        non_empty_lines.append((raw_line, saw_ws_since_prev))
        saw_ws_since_prev = False

    merged: list[SpanSegment] = []
    for idx, (line_spans, had_ws_line) in enumerate(non_empty_lines):
        if idx > 0 and merged:
            first_span = line_spans[0]
            first_stripped = first_span.text.lstrip(" \t")
            prev_text = merged[-1].text

            if (
                first_stripped
                and first_span.is_legacy
                and first_stripped[0] in LEGACY_CLUSTER_CONTINUATIONS
            ):
                # Rejoin broken syllable/ottakshara/anusvara cleanly without a word space
                merged[-1].text = prev_text.rstrip(" \t")
                line_spans = [
                    TextSpan(
                        text=first_stripped,
                        font=first_span.font,
                        size=first_span.size,
                        bbox=first_span.bbox,
                        line_no=first_span.line_no,
                        block_no=first_span.block_no,
                        is_legacy=first_span.is_legacy,
                    ),
                    *line_spans[1:],
                ]
            else:
                has_explicit_space = (
                    had_ws_line
                    or prev_text.endswith((" ", "\t", "\n"))
                    or first_span.text.startswith((" ", "\t", "\n"))
                )
                if has_explicit_space:
                    if not prev_text.endswith((" ", "\t", "\n")) and not first_span.text.startswith(
                        (" ", "\t", "\n")
                    ):
                        merged[-1].text += " "
                elif explicit_space_breaks == 0:
                    # PDF strips trailing line-wrap spaces everywhere -> inject word space
                    merged[-1].text += " "
                elif prev_text and prev_text[-1] in _SENTENCE_END_PUNCT:
                    merged[-1].text += " "
                # Otherwise PDF uses explicit spaces on word-boundary wraps and omits space
                # on mid-word wraps (e.g. ZÉ£Àßg + ÁAiÀÄ), so join seamlessly.

        for span in line_spans:
            _append_span(merged, span, span.text)

    for seg in merged:
        if seg.is_legacy:
            seg.text = _SPACE_BEFORE_CONTINUATION_RE.sub("", seg.text)
            seg.text = _MID_ASPIRATE_SPACE_RE.sub(r"\1s", seg.text)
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
        if not any(seg.text.strip() for seg in segments):
            continue

        # Heal cross-block split if next block begins with a dependent legacy glyph
        if (
            paragraphs
            and segments[0].is_legacy
            and segments[0].text.lstrip(" \t")
            and segments[0].text.lstrip(" \t")[0] in LEGACY_CLUSTER_CONTINUATIONS
        ):
            paragraphs[-1][-1].text = paragraphs[-1][-1].text.rstrip(" \t")
            first_seg = segments[0]
            first_seg.text = first_seg.text.lstrip(" \t")
            for seg in segments:
                if (
                    paragraphs[-1][-1].font == seg.font
                    and paragraphs[-1][-1].is_legacy == seg.is_legacy
                ):
                    paragraphs[-1][-1].text += seg.text
                else:
                    paragraphs[-1].append(seg)
            continue

        paragraphs.append(segments)

    return paragraphs
