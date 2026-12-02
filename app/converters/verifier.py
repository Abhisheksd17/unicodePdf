"""Verification helper to compare converter output against manually verified Kannada text."""

import argparse
from difflib import SequenceMatcher
import json
from pathlib import Path

from app.converters.registry import get_converter_for_font


def compare_against_reference(
    font_name: str, legacy_sample: str, expected_unicode: str
) -> dict:
    converter = get_converter_for_font(font_name)
    if converter is None:
        raise ValueError(f"No converter registered for font: {font_name}")

    result = converter.convert(legacy_sample)
    similarity = SequenceMatcher(None, result.unicode_text, expected_unicode).ratio()
    return {
        "font_name": font_name,
        "exact_match": result.unicode_text == expected_unicode,
        "similarity": round(similarity, 4),
        "actual": result.unicode_text,
        "expected": expected_unicode,
        "unmapped_tokens": dict(result.unmapped_tokens),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify legacy Kannada converter accuracy")
    parser.add_argument("--font", required=True, help="Font name (e.g., BRHKasturi, BRHKannadaRN)")
    parser.add_argument("--legacy-file", required=True, type=Path)
    parser.add_argument("--expected-file", required=True, type=Path)
    args = parser.parse_args()

    report = compare_against_reference(
        args.font,
        args.legacy_file.read_text(encoding="utf-8"),
        args.expected_file.read_text(encoding="utf-8"),
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
