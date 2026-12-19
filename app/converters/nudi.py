from app.converters.base import BaseLegacyConverter, ConversionResult
from app.converters.brh_kasturi import SHARED_BRH_WINANSI_TOKENS
from app.converters.tokenizer import BarahaLegacyEngine, TokenSpec

# Kept isolated so any Nudi-specific WinAnsi glyph divergence discovered on
# Karnataka Govt / Vishwa Kannada Sammelana PDFs can be overridden cleanly.
NUDI_OVERRIDES: dict[str, TokenSpec] = {}


class NudiConverter(BaseLegacyConverter):
    """Converter for legacy Nudi ASCII-Kannada fonts (e.g., Nudi01e, Nudi04e, NudiAkshara)."""

    font_family = "Nudi"

    def __init__(self, overrides: dict[str, TokenSpec] | None = None) -> None:
        table = dict(SHARED_BRH_WINANSI_TOKENS)
        table.update(NUDI_OVERRIDES)
        if overrides:
            table.update(overrides)
        self._engine = BarahaLegacyEngine(table)

    def convert(self, legacy_text: str) -> ConversionResult:
        return self._engine.convert(legacy_text)
