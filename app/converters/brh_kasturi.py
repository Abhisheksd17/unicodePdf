from app.converters.base import BaseLegacyConverter, ConversionResult
from app.converters.tokenizer import BarahaLegacyEngine, TokenKind, TokenSpec

# Verified starter mapping table validated against embedded BRHKasturi & BRHKannadaRN
# WinAnsi glyph sequences observed in sample PDF pages. Extend via app/converters/verifier.py.
SHARED_BRH_WINANSI_TOKENS: dict[str, TokenSpec] = {
    # Independent vowels
    "C": TokenSpec(TokenKind.INDEPENDENT_VOWEL, "ಅ"),
    "D": TokenSpec(TokenKind.INDEPENDENT_VOWEL, "ಆ"),
    "E": TokenSpec(TokenKind.INDEPENDENT_VOWEL, "ಇ"),
    "F": TokenSpec(TokenKind.INDEPENDENT_VOWEL, "ಈ"),
    "G": TokenSpec(TokenKind.INDEPENDENT_VOWEL, "ಉ"),
    "H": TokenSpec(TokenKind.INDEPENDENT_VOWEL, "ಊ"),
    "J": TokenSpec(TokenKind.INDEPENDENT_VOWEL, "ಎ"),
    "K": TokenSpec(TokenKind.INDEPENDENT_VOWEL, "ಏ"),
    "L": TokenSpec(TokenKind.INDEPENDENT_VOWEL, "ಐ"),
    "M": TokenSpec(TokenKind.INDEPENDENT_VOWEL, "ಒ"),
    "N": TokenSpec(TokenKind.INDEPENDENT_VOWEL, "ಓ"),
    "O": TokenSpec(TokenKind.INDEPENDENT_VOWEL, "ಔ"),
    # Multi-character base consonants (ordered before single-char rules by tokenizer)
    "ªÀÄ": TokenSpec(TokenKind.CONSONANT, "ಮ"),
    "ªÉÄÃ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಮ|ೇ"),
    "ªÉÄ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಮ|ೆ"),
    "AiÀÄ": TokenSpec(TokenKind.CONSONANT, "ಯ"),
    "0iÀÄ": TokenSpec(TokenKind.CONSONANT, "ಯ"),
    "AiÀiÁ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಯ|ಾ"),
    "0iÀiÁ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಯ|ಾ"),
    "ªÀ": TokenSpec(TokenKind.CONSONANT, "ವ"),
    "PÀ": TokenSpec(TokenKind.CONSONANT, "ಕ"),
    "UÀ": TokenSpec(TokenKind.CONSONANT, "ಗ"),
    "ZÀ": TokenSpec(TokenKind.CONSONANT, "ಚ"),
    "d": TokenSpec(TokenKind.CONSONANT, "ಜ"),
    "vÀ": TokenSpec(TokenKind.CONSONANT, "ತ"),
    "zÀ": TokenSpec(TokenKind.CONSONANT, "ದ"),
    "zsÀ": TokenSpec(TokenKind.CONSONANT, "ಧ"),
    "£À": TokenSpec(TokenKind.CONSONANT, "ನ"),
    "¥À": TokenSpec(TokenKind.CONSONANT, "ಪ"),
    "¨À": TokenSpec(TokenKind.CONSONANT, "ಬ"),
    "¨sÀ": TokenSpec(TokenKind.CONSONANT, "ಭ"),
    "gÀ": TokenSpec(TokenKind.CONSONANT, "ರ"),
    "®": TokenSpec(TokenKind.CONSONANT, "ಲ"),
    "¯À": TokenSpec(TokenKind.CONSONANT, "ಲ"),
    "¸À": TokenSpec(TokenKind.CONSONANT, "ಸ"),
    "ºÀ": TokenSpec(TokenKind.CONSONANT, "ಹ"),
    "¼À": TokenSpec(TokenKind.CONSONANT, "ಳ"),
    # Base consonants combined directly with vowel signs (e.g., É, ÉÊ, Á, ÉÆÃ, built-in ಿ)
    "PÁ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಕ|ಾ"),
    "UÁ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಗ|ಾ"),
    "zÁ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ದ|ಾ"),
    "zsÁ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಧ|ಾ"),
    "gÁ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ರ|ಾ"),
    "¸Á": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಸ|ಾ"),
    "ºÁ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಹ|ಾ"),
    "zÉ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ದ|ೆ"),
    "zÉÃ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ದ|ೇ"),
    "¯É": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಲ|ೆ"),
    "¨ÉÊ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಬ|ೈ"),
    "¨sÉÊ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಭ|ೈ"),
    "gÉÆÃ": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ರ|ೋ"),
    "r": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಡ|ಿ"),
    "¤": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ನ|ಿ"),
    "°": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಲ|ಿ"),
    "¹": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಸ|ಿ"),
    # Pure virama (halant) consonants
    "¸ï": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಸ|್"),
    "¯ï": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ಲ|್"),
    "£ï": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ನ|್"),
    "gï": TokenSpec(TokenKind.CONSONANT_WITH_MATRA, "ರ|್"),
    # Dependent vowel signs (matras)
    "Á": TokenSpec(TokenKind.MATRA, "ಾ"),
    "Ä": TokenSpec(TokenKind.MATRA, "ು"),
    "Å": TokenSpec(TokenKind.MATRA, "ು"),
    "Æ": TokenSpec(TokenKind.MATRA, "ೂ"),
    "Ç": TokenSpec(TokenKind.MATRA, "ೂ"),
    "È": TokenSpec(TokenKind.MATRA, "ೃ"),
    "É": TokenSpec(TokenKind.MATRA, "ೆ"),
    "ÉÃ": TokenSpec(TokenKind.MATRA, "ೇ"),
    "ÉÊ": TokenSpec(TokenKind.MATRA, "ೈ"),
    "ÉÆ": TokenSpec(TokenKind.MATRA, "ೊ"),
    "ÉÆÃ": TokenSpec(TokenKind.MATRA, "ೋ"),
    "ï": TokenSpec(TokenKind.MATRA, "್"),
    # Ottaksharas (subscript conjuncts — reordered before vowel signs by engine)
    "Û": TokenSpec(TokenKind.OTTAKSHARA, "ತ"),
    "ß": TokenSpec(TokenKind.OTTAKSHARA, "ನ"),
    "à": TokenSpec(TokenKind.OTTAKSHARA, "ಪ"),
    "å": TokenSpec(TokenKind.OTTAKSHARA, "ಯ"),
    "æ": TokenSpec(TokenKind.OTTAKSHARA, "ರ"),
    "è": TokenSpec(TokenKind.OTTAKSHARA, "ಲ"),
    # Yogavahas
    "A": TokenSpec(TokenKind.YOGAVAHA, "ಂ"),
    "B": TokenSpec(TokenKind.YOGAVAHA, "ಃ"),
}


class BRHKasturiConverter(BaseLegacyConverter):
    """Converter for BRHKasturi (and subset variants like DOBMOP+BRHKasturi)."""

    font_family = "BRHKasturi"

    def __init__(self, overrides: dict[str, TokenSpec] | None = None) -> None:
        table = dict(SHARED_BRH_WINANSI_TOKENS)
        if overrides:
            table.update(overrides)
        self._engine = BarahaLegacyEngine(table)

    def convert(self, legacy_text: str) -> ConversionResult:
        return self._engine.convert(legacy_text)
