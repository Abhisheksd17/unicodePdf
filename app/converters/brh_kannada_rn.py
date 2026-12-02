from app.converters.base import BaseLegacyConverter, ConversionResult
from app.converters.brh_kasturi import SHARED_BRH_WINANSI_TOKENS
from app.converters.tokenizer import BarahaLegacyEngine, TokenSpec

# Kept isolated from BRHKasturiConverter so any font-specific WinAnsi glyph
# divergence discovered during golden-corpus testing can be overridden cleanly.
BRH_KANNADA_RN_OVERRIDES: dict[str, TokenSpec] = {}


class BRHKannadaRNConverter(BaseLegacyConverter):
    """Converter for BRHKannadaRN."""

    font_family = "BRHKannadaRN"

    def __init__(self, overrides: dict[str, TokenSpec] | None = None) -> None:
        table = dict(SHARED_BRH_WINANSI_TOKENS)
        table.update(BRH_KANNADA_RN_OVERRIDES)
        if overrides:
            table.update(overrides)
        self._engine = BarahaLegacyEngine(table)

    def convert(self, legacy_text: str) -> ConversionResult:
        return self._engine.convert(legacy_text)
