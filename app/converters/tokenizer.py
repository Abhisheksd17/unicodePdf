from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
import unicodedata

from app.converters.base import ConversionResult

KANNADA_VIRAMA = "\u0ccd"


class TokenKind(StrEnum):
    INDEPENDENT_VOWEL = "independent_vowel"
    CONSONANT = "consonant"
    CONSONANT_WITH_MATRA = "consonant_with_matra"
    OTTAKSHARA = "ottakshara"
    MATRA = "matra"
    YOGAVAHA = "yogavaha"  # Anusvara ಂ or Visarga ಃ
    PASSTHROUGH = "passthrough"
    UNMAPPED = "unmapped"


@dataclass(frozen=True)
class TokenSpec:
    kind: TokenKind
    value: str


@dataclass
class SyllableState:
    """Tracks the active Kannada akshara so ottaksharas reorder before vowel signs."""

    base_consonants: list[str]
    matra: str = ""
    yogavaha: str = ""

    def render(self) -> str:
        if not self.base_consonants:
            return self.matra + self.yogavaha
        cluster = KANNADA_VIRAMA.join(self.base_consonants)
        return cluster + self.matra + self.yogavaha


class BarahaLegacyEngine:
    """Longest-match tokenizer and Kannada akshara reassembler for BRH legacy fonts."""

    def __init__(self, token_table: dict[str, TokenSpec]) -> None:
        self._table = token_table
        # Sort longest tokens first so multi-char glyphs (e.g., ªÉÄÃ, 0iÀÄ, ¨sÉÊ) win.
        self._sorted_keys = sorted(token_table.keys(), key=len, reverse=True)
        self._max_len = len(self._sorted_keys[0]) if self._sorted_keys else 1

    def convert(self, text: str) -> ConversionResult:
        output: list[str] = []
        unmapped: Counter[str] = Counter()
        token_count = 0
        current: SyllableState | None = None

        def flush_syllable() -> None:
            nonlocal current
            if current is not None:
                output.append(current.render())
                current = None

        i = 0
        n = len(text)
        while i < n:
            matched_spec: TokenSpec | None = None
            matched_len = 0

            limit = min(self._max_len, n - i)
            for length in range(limit, 0, -1):
                candidate = text[i : i + length]
                spec = self._table.get(candidate)
                if spec is not None:
                    matched_spec = spec
                    matched_len = length
                    break

            if matched_spec is None:
                ch = text[i]
                flush_syllable()
                if ch.isascii() and (ch.isdigit() or ch.isspace() or ch in ".,;:!?()-/\"'[]"):
                    output.append(ch)
                elif ch in "\n\r\t ":
                    output.append(ch)
                else:
                    unmapped[ch] += 1
                    output.append(ch)
                i += 1
                token_count += 1
                continue

            i += matched_len
            token_count += 1

            if matched_spec.kind == TokenKind.CONSONANT:
                flush_syllable()
                current = SyllableState(base_consonants=[matched_spec.value])
            elif matched_spec.kind == TokenKind.CONSONANT_WITH_MATRA:
                flush_syllable()
                # Value encoded as "<consonant>|<matra>"
                cons, matra = matched_spec.value.split("|", 1)
                current = SyllableState(base_consonants=[cons], matra=matra)
            elif matched_spec.kind == TokenKind.OTTAKSHARA:
                if current is not None:
                    # Reorder subscript consonant BEFORE any matra already seen (e.g. £ÀÄß -> ನ್ನು)
                    current.base_consonants.append(matched_spec.value)
                else:
                    output.append(KANNADA_VIRAMA + matched_spec.value)
            elif matched_spec.kind == TokenKind.MATRA:
                if current is not None:
                    current.matra = matched_spec.value
                else:
                    output.append(matched_spec.value)
            elif matched_spec.kind == TokenKind.YOGAVAHA:
                if current is not None:
                    current.yogavaha += matched_spec.value
                    flush_syllable()
                elif output:
                    output[-1] = output[-1] + matched_spec.value
                else:
                    output.append(matched_spec.value)
            else:
                flush_syllable()
                output.append(matched_spec.value)

        flush_syllable()
        normalized = unicodedata.normalize("NFC", "".join(output))
        return ConversionResult(
            unicode_text=normalized,
            unmapped_tokens=unmapped,
            token_count=token_count,
        )
