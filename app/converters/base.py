from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class ConversionResult:
    """Converted Unicode text plus unmapped legacy token telemetry."""

    unicode_text: str
    unmapped_tokens: Counter[str] = field(default_factory=Counter)
    token_count: int = 0

    @property
    def unmapped_count(self) -> int:
        return sum(self.unmapped_tokens.values())


class BaseLegacyConverter(ABC):
    """Base contract for independent legacy Kannada font converters."""

    font_family: str

    @abstractmethod
    def convert(self, legacy_text: str) -> ConversionResult:
        """Convert legacy-encoded text into normalized NFC Unicode Kannada."""
        raise NotImplementedError
