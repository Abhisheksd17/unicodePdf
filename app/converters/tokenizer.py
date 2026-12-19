from collections import Counter
from dataclasses import dataclass
from enum import StrEnum
import unicodedata

from app.converters.base import ConversionResult

KANNADA_VIRAMA = "\u0ccd"

_LENGTHEN_MATRA: dict[str, str] = {
    "ೆ": "ೇ",
    "ೊ": "ೋ",
    "ಿ": "ೀ",
}

_MAHAPRANA_UPGRADE: dict[str, str] = {
    "ದ": "ಧ",
    "ಬ": "ಭ",
    "ಡ": "ಢ",
    "ಪ": "ಫ",
    "ಗ": "ಘ",
    "ಜ": "ಝ",
    "ಚ": "ಛ",
    "ಕ": "ಖ",
    "ತ": "ಥ",
    "ಟ": "ಠ",
}


class TokenKind(StrEnum):
    INDEPENDENT_VOWEL = "independent_vowel"
    CONSONANT = "consonant"
    CONSONANT_WITH_MATRA = "consonant_with_matra"
    OTTAKSHARA = "ottakshara"
    MATRA = "matra"
    LENGTHEN = "lengthen"          # Ã: ೆ->ೇ, ೊ->ೋ, ಿ->ೀ
    OO_OR_O = "oo_or_o"            # Æ: if matra=='ೆ' -> 'ೊ', else 'ೂ'
    AI_MODIFIER = "ai_modifier"    # Ê: if matra=='ೆ' -> 'ೈ', else 'ೈ'
    MAHAPRANA = "mahaprana"        # ü: aspirates active base consonant (©ü -> ಭಿ, ¢ü -> ಧಿ)
    ARKAVATTU = "arkavattu"        # ð: prepends ರ + ್ before active akshara
    INHERENT_FINISH = "inherent"   # À: finishes inherent 'ಅ' shape (no-op on active consonant)
    JOINER_NOOP = "joiner_noop"    # ö / ÷: visual joiner in Baraha fonts before ottakshara
    YOGAVAHA = "yogavaha"          # Anusvara ಂ or Visarga ಃ
    PASSTHROUGH = "passthrough"


@dataclass(frozen=True)
class TokenSpec:
    kind: TokenKind
    value: str = ""


@dataclass
class SyllableState:
    """Tracks active Kannada akshara so ottaksharas, arkavattu, and split matras reorder canonically."""

    base_consonants: list[str]
    matra: str = ""
    yogavaha: str = ""
    has_arkavattu: bool = False

    def render(self) -> str:
        if not self.base_consonants:
            prefix = "ರ" + KANNADA_VIRAMA if self.has_arkavattu else ""
            return prefix + self.matra + self.yogavaha

        cluster = KANNADA_VIRAMA.join(self.base_consonants)
        if self.has_arkavattu:
            cluster = "ರ" + KANNADA_VIRAMA + cluster
        return cluster + self.matra + self.yogavaha


class BarahaLegacyEngine:
    """Longest-match tokenizer and Kannada akshara reassembler for BRH legacy fonts."""

    def __init__(self, token_table: dict[str, TokenSpec]) -> None:
        self._table = token_table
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
                if ch.isascii() and (
                    ch.isdigit()
                    or ch.isspace()
                    or ch in ".,;:!?()-+/\"'[]=`>|~"
                ):
                    output.append(ch)
                elif ch in "\n\r\t ‘’“”–—":
                    output.append(ch)
                else:
                    unmapped[ch] += 1
                    output.append(ch)
                i += 1
                token_count += 1
                continue

            i += matched_len
            token_count += 1
            kind = matched_spec.kind

            if kind == TokenKind.CONSONANT:
                flush_syllable()
                current = SyllableState(base_consonants=[matched_spec.value])
            elif kind == TokenKind.CONSONANT_WITH_MATRA:
                flush_syllable()
                cons, matra = matched_spec.value.split("|", 1)
                current = SyllableState(base_consonants=[cons], matra=matra)
            elif kind == TokenKind.OTTAKSHARA:
                if current is not None:
                    current.base_consonants.append(matched_spec.value)
                else:
                    output.append(KANNADA_VIRAMA + matched_spec.value)
            elif kind == TokenKind.MATRA:
                if current is not None:
                    current.matra = matched_spec.value
                else:
                    output.append(matched_spec.value)
            elif kind == TokenKind.LENGTHEN:
                if current is not None:
                    current.matra = _LENGTHEN_MATRA.get(current.matra, current.matra)
                else:
                    output.append("ೀ")
            elif kind == TokenKind.OO_OR_O:
                if current is not None:
                    current.matra = "ೊ" if current.matra == "ೆ" else "ೂ"
                else:
                    output.append("ೂ")
            elif kind == TokenKind.AI_MODIFIER:
                if current is not None:
                    current.matra = "ೈ"
                else:
                    output.append("ೈ")
            elif kind == TokenKind.MAHAPRANA:
                if current is not None and current.base_consonants:
                    last = current.base_consonants[-1]
                    current.base_consonants[-1] = _MAHAPRANA_UPGRADE.get(last, last)
            elif kind == TokenKind.ARKAVATTU:
                if current is not None:
                    current.has_arkavattu = True
                else:
                    output.append("ರ" + KANNADA_VIRAMA)
            elif kind in (TokenKind.INHERENT_FINISH, TokenKind.JOINER_NOOP):
                # Inherent vowel / visual spacer inside active syllable
                pass
            elif kind == TokenKind.YOGAVAHA:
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
