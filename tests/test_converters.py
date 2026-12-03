import pytest

from app.converters.registry import get_converter_for_font, normalize_font_name
from app.pdf.inspector import TextSpan
from app.pdf.layout_reconstructor import group_spans_into_paragraphs


def test_font_subset_normalization() -> None:
    assert normalize_font_name("DOBMOP+BRHKasturi") == "BRHKasturi"
    assert normalize_font_name("BRHKannadaRN") == "BRHKannadaRN"
    assert get_converter_for_font("DOBMOP+BRHKasturi") is not None
    assert get_converter_for_font("BRHKannadaRN") is not None
    assert get_converter_for_font("NotoSansKannada-Regular") is None


def test_brh_kasturi_verified_words() -> None:
    conv = get_converter_for_font("DOBMOP+BRHKasturi")
    assert conv is not None

    title = conv.convert("UÀÈºÀ¨sÀAUÀ")
    assert title.unicode_text == "ಗೃಹಭಂಗ"
    assert title.unmapped_count == 0

    heading = conv.convert("ªÀÄÄ£ÀÄßr")
    assert heading.unicode_text == "ಮುನ್ನುಡಿ"
    assert heading.unmapped_count == 0


def test_brh_kannada_rn_verified_words_and_mixed_digits() -> None:
    conv = get_converter_for_font("BRHKannadaRN")
    assert conv is not None

    author = conv.convert("J¸ï J¯ï ¨sÉÊgÀ¥Àà")
    assert author.unicode_text == "ಎಸ್ ಎಲ್ ಭೈರಪ್ಪ"
    assert author.unmapped_count == 0

    date_line = conv.convert("1970, ªÉÄÃ 15")
    assert date_line.unicode_text == "1970, ಮೇ 15"
    assert date_line.unmapped_count == 0

    # Both AiÀÄ and 0iÀÄ map cleanly to ಯ without breaking literal digits like 1 or 6
    assert conv.convert("CzsÁåAiÀÄ 1").unicode_text == "ಅಧ್ಯಾಯ 1"
    assert conv.convert("CzsÁå0iÀÄ 6").unicode_text == "ಅಧ್ಯಾಯ 6"
    assert conv.convert("PÀvÀÛ¯É0iÀÄ").unicode_text == "ಕತ್ತಲೆಯ"
    assert conv.convert("MA¨ÉÊ£ÀÆgÀ").unicode_text == "ಒಂಬೈನೂರ"
    assert conv.convert("gÁªÀÄ¸ÀAzÀæzÀ").unicode_text == "ರಾಮಸಂದ್ರದ"


@pytest.mark.parametrize(
    ("legacy", "expected"),
    [
        # Arkavattu reordering
        ("zsÀªÀÄð²æÃ", "ಧರ್ಮಶ್ರೀ"),
        ("ªÀVðÃPÀgÀt", "ವರ್ಗೀಕರಣ"),
        ("¥Á±ÀéðzÀ°è", "ಪಾರ್ಶ್ವದಲ್ಲಿ"),
        # Mahaprana i-form upgrade (ü)
        ("CªÀ¢üAiÀÄ°è", "ಅವಧಿಯಲ್ಲಿ"),
        ("UÀdUÀA©üÃgÀ", "ಗಜಗಂಭೀರ"),
        # Visual joiners (ö, ÷) and split ai/ottakshara
        ("£À®ªÀvÉÛöÊzÀgÀ", "ನಲವತ್ತೈದರ"),
        ("vÀ¥ÀÅöà", "ತಪ್ಪು"),
        ("¨sÀPÀë÷å¨sÉÆÃdåUÀ¼À£Éß®è", "ಭಕ್ಷ್ಯಭೋಜ್ಯಗಳನ್ನೆಲ್ಲ"),
        ("¥ÀæeÉÔ÷ß", "ಪ್ರಜ್ಞೆ"),
        # ಮ vs ವ vowel variants & pure virama forms
        ("ªÉÆzÀ®", "ಮೊದಲ"),
        ("zÉÃ±ÀªÉÇÃ", "ದೇಶವೋ"),
        ("UÀAUÀªÀiï", "ಗಂಗಮ್"),
        ("gÀÆ¥ÁAiÀiï", "ರೂಪಾಯ್"),
        ("¥sËwAiÀiÁzÀªÉÄÃ¯É", "ಫೌತಿಯಾದಮೇಲೆ"),
        # Rare consonants & stacked conjuncts
        ("CAvÀªÀÄÄðTAiÀiÁV", "ಅಂತರ್ಮುಖಿಯಾಗಿ"),
        ("gÀhÄ¼À", "ಝಳ"),
        ("czÀæ", "ಛಿದ್ರ"),
        ("PÀApÃeÉÆÃ¬Ä¸À", "ಕಂಠೀಜೋಯಿಸ"),
        ("±Á¹ÛçUÀ¼ÀÄ", "ಶಾಸ್ತ್ರಿಗಳು"),
        ("QæAiÉÄ", "ಕ್ರಿಯೆ"),
    ],
)
def test_complex_conjuncts_and_rare_glyphs(legacy: str, expected: str) -> None:
    conv = get_converter_for_font("BRHKannadaRN")
    assert conv is not None
    res = conv.convert(legacy)
    assert res.unicode_text == expected
    assert res.unmapped_count == 0


def test_line_wrap_cluster_rejoining() -> None:
    conv = get_converter_for_font("BRHKannadaRN")
    assert conv is not None

    spans = [
        TextSpan("¤°", "BRHKannadaRN", 11.0, (0, 0, 20, 12), line_no=0, block_no=0, is_legacy=True),
        # Spurious whitespace-only line inserted before ottakshara continuation
        TextSpan(" ", "BRHKannadaRN", 11.0, (0, 12, 22, 12), line_no=1, block_no=0, is_legacy=True),
        TextSpan("è¹zÀ ", "BRHKannadaRN", 11.0, (0, 14, 30, 26), line_no=2, block_no=0, is_legacy=True),
        TextSpan("zÀ°", "BRHKannadaRN", 11.0, (0, 28, 25, 40), line_no=3, block_no=0, is_legacy=True),
        TextSpan("ègÀÄªÀÅzÉÃ ", "BRHKannadaRN", 11.0, (0, 42, 60, 54), line_no=4, block_no=0, is_legacy=True),
        TextSpan("UÁæªÀ", "BRHKannadaRN", 11.0, (0, 56, 40, 68), line_no=5, block_no=0, is_legacy=True),
        TextSpan("ÄzÀ ", "BRHKannadaRN", 11.0, (0, 70, 20, 82), line_no=6, block_no=0, is_legacy=True),
        # Anusvara & mid-word consonant wrap (no trailing space on wrapped line)
        TextSpan("²ªÀ°", "BRHKannadaRN", 11.0, (0, 84, 30, 96), line_no=7, block_no=0, is_legacy=True),
        TextSpan(" ", "BRHKannadaRN", 11.0, (0, 84, 32, 96), line_no=8, block_no=0, is_legacy=True),
        TextSpan("AUÉÃUËqÀ ", "BRHKannadaRN", 11.0, (0, 98, 50, 110), line_no=9, block_no=0, is_legacy=True),
        TextSpan("£ÉÆÃ", "BRHKannadaRN", 11.0, (0, 112, 30, 124), line_no=10, block_no=0, is_legacy=True),
        TextSpan("qÀ§®èªÀgÀ ", "BRHKannadaRN", 11.0, (0, 126, 60, 138), line_no=11, block_no=0, is_legacy=True),
        # Inline spurious space before lengthening mark Ã
        TextSpan("ºÉÃ½¢ Ã¤", "BRHKannadaRN", 11.0, (0, 140, 50, 152), line_no=12, block_no=0, is_legacy=True),
    ]
    paragraphs = group_spans_into_paragraphs(spans)
    assert len(paragraphs) == 1
    merged_legacy = "".join(seg.text for seg in paragraphs[0])
    assert (
        conv.convert(merged_legacy).unicode_text
        == "ನಿಲ್ಲಿಸಿದ ದಲ್ಲಿರುವುದೇ ಗ್ರಾಮದ ಶಿವಲಿಂಗೇಗೌಡ ನೋಡಬಲ್ಲವರ ಹೇಳಿದೀನಿ"
    )


def test_unmapped_glyphs_are_tracked() -> None:
    conv = get_converter_for_font("BRHKannadaRN")
    assert conv is not None

    res = conv.convert("UÀ§ñ")
    assert res.unmapped_count == 1
    assert res.unmapped_tokens["ñ"] == 1
