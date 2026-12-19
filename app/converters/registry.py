import re

from app.converters.base import BaseLegacyConverter
from app.converters.brh_kannada_rn import BRHKannadaRNConverter
from app.converters.brh_kasturi import BRHKasturiConverter
from app.converters.nudi import NudiConverter

# Strips 6-letter PDF font subset tag prefixes like "DOBMOP+BRHKasturi"
_SUBSET_PREFIX_RE = re.compile(r"^[A-Z]{6}\+")

_CONVERTERS: dict[str, BaseLegacyConverter] = {
    "brhkasturi": BRHKasturiConverter(),
    "brhkannadarn": BRHKannadaRNConverter(),
    "nudi": NudiConverter(),
}


def normalize_font_name(raw_font_name: str) -> str:
    """Strip PDF subset prefixes and whitespace for canonical font matching."""
    cleaned = _SUBSET_PREFIX_RE.sub("", raw_font_name.strip())
    return cleaned


def get_converter_for_font(raw_font_name: str) -> BaseLegacyConverter | None:
    """Return the matching legacy converter or None if font is Unicode/unknown."""
    canonical = normalize_font_name(raw_font_name).lower()
    if canonical in _CONVERTERS:
        return _CONVERTERS[canonical]
    for key, converter in _CONVERTERS.items():
        if key in canonical:
            return converter
    return None
