import pytest

from app.converters.registry import get_converter_for_font, normalize_font_name
from app.db.models import PageRoute
from app.pdf.inspector import (
    TextSpan,
    inspect_page,
    is_garbled_kannada_unicode,
    is_legacy_brh_nudi_text,
)
from app.services.conversion_pipeline import ConversionPipeline
from app.pdf.layout_reconstructor import group_spans_into_paragraphs


def test_font_subset_normalization() -> None:
    assert normalize_font_name("DOBMOP+BRHKasturi") == "BRHKasturi"
    assert normalize_font_name("BRHKannadaRN") == "BRHKannadaRN"
    assert normalize_font_name("ABCDEF+Nudi01e") == "Nudi01e"
    assert get_converter_for_font("DOBMOP+BRHKasturi") is not None
    assert get_converter_for_font("BRHKannadaRN") is not None
    assert get_converter_for_font("ABCDEF+Nudi01e") is not None
    assert get_converter_for_font("Nudi-04-e") is not None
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
        ("zÀ°èAiÉÄÃ", "ದಲ್ಲಿಯೇ"),
        ("UÁzÉ0iÉÄÃ", "ಗಾದೆಯೇ"),
        ("CAwÃAiÉÄÃ£ÉÆÃ", "ಅಂತೀಯೇನೋ"),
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


def test_garbled_kannada_unicode_detection_and_ocr_routing() -> None:
    garbled = (
        "ಒಣಗಿ ಮರ್ುರುಟಿದ ಭಾಗಿೀರಥಿಯ ಕೀಚುಗಾಯಿ ದೆೀಹಕ್ಕೆಕಾ ಸ್ಕಾನುನ್ನ ಮಾಡಿಸ, "
        "ಮರ್ಡಿಯುಡಿಸ, ಯಥಾವತ್ಸಾತಗಿ ಪೂಜೆ ನೆೈವೆೀದಾಯದಿಗಳು"
    )
    clean = (
        "ಒಣಗಿ ಮುರುಟಿದ ಭಾಗೀರಥಿಯ ಕೀಚುಗಾಯಿ ದೇಹಕ್ಕೆ ಸ್ನಾನ ಮಾಡಿಸಿ, "
        "ಮಡಿಯುಡಿಸಿ, ಯಥಾವತ್ತಾಗಿ ಪೂಜೆ ನೈವೇದ್ಯಾದಿಗಳು ವಿಮರ್ಶೆ ಪರಾಮರ್ಶೆ"
    )
    assert is_garbled_kannada_unicode(garbled) is True
    assert is_garbled_kannada_unicode(clean) is False
    assert is_garbled_kannada_unicode("Hello world 12345") is False

    class _FakeRect:
        width = 595.0
        height = 842.0

    class _FakePage:
        rect = _FakeRect()

        def __init__(self, text: str, font: str) -> None:
            self._text = text
            self._font = font

        def get_text(self, mode: str, flags: int = 0) -> dict:
            assert mode == "dict"
            return {
                "blocks": [
                    {
                        "type": 0,
                        "lines": [
                            {
                                "spans": [
                                    {
                                        "text": self._text,
                                        "font": self._font,
                                        "size": 12.0,
                                        "bbox": (0.0, 0.0, 100.0, 12.0),
                                    }
                                ]
                            }
                        ],
                    }
                ]
            }

        def get_images(self, full: bool = False) -> list:
            return []

    garbled_inspected = inspect_page(_FakePage(garbled, "ABCDEF+BrokenKannada"), 2)
    assert garbled_inspected.has_garbled_unicode is True
    assert garbled_inspected.route == PageRoute.OCR

    title_text = "ಸಂಸ್ಕಾಕಾರ ಯು ಆರ್ ಅನಂತಮೂರ್ತಿರ ಅಧ್ಯಯನ್ನ-ಪರಾಮರ್ಶೆರ್ಶೆಗೆ"
    title_inspected = inspect_page(
        _FakePage(title_text, "ABCDEF+BrokenKannada"),
        1,
        forced_ocr_fonts={"BrokenKannada"},
    )
    assert title_inspected.route == PageRoute.OCR

    clean_inspected = inspect_page(_FakePage(clean, "NotoSansKannada"), 1)
    assert clean_inspected.has_garbled_unicode is False
    assert clean_inspected.route == PageRoute.UNICODE_PASSTHROUGH


def test_nudi_chidambara_rahasya_verified_text_and_spacing() -> None:
    conv = get_converter_for_font("ABCDEF+Nudi01e")
    assert conv is not None

    samples = [
        ("azÀA§gÀ gÀºÀ¸Àå", "ಚಿದಂಬರ ರಹಸ್ಯ"),
        ("PÉ.¦. ¥ÀÇtðZÀAzÀæ vÉÃd¹é", "ಕೆ.ಪಿ. ಪೂರ್ಣಚಂದ್ರ ತೇಜಸ್ವಿ"),
        ("PÀ£ÀßqÀ ªÀÄvÀÄÛ ¸ÀA¸ÀÌøw E¯ÁSÉ", "ಕನ್ನಡ ಮತ್ತು ಸಂಸ್ಕೃತಿ ಇಲಾಖೆ"),
        ("®QëöäÃ£ÁgÁAiÀÄt ¨sÀlÖ", "ಲಕ್ಷ್ಮೀನಾರಾಯಣ ಭಟ್ಟ"),
        ("PÀÈvÀdÕvÉUÀ¼ÀÄ", "ಕೃತಜ್ಞತೆಗಳು"),
        ("¥ÀÉÇæ. J¯ï.J¸ï.", "ಪ್ರೊ. ಎಲ್.ಎಸ್."),
        ("gÀªÉÄÃ±ï ©.gÀhÄ¼ÀQ", "ರಮೇಶ್ ಬಿ.ಝಳಕಿ"),
        ("¹jUÀ£ÀßqÀA UÉ¯ÉÎ!", "ಸಿರಿಗನ್ನಡಂ ಗೆಲ್ಗೆ!"),
        ("``«±ÀéPÀ£ÀßqÀ ¸ÀªÉÄäÃ¼À£À’’", "''ವಿಶ್ವಕನ್ನಡ ಸಮ್ಮೇಳನ’’"),
        ("100 + 256", "100 + 256"),
    ]
    for legacy, expected in samples:
        res = conv.convert(legacy)
        assert res.unicode_text == expected
        assert res.unmapped_count == 0

    spaced_spans = [
        TextSpan(
            "«±À éPÀ£ÀßqÀ gÀZÀ£ÁvÀ äPÀ Cz sÀ åPÀëvÉAiÀÄ°è «zÁ éA¸À ®PÀÌ¥À àUËqÀ ºÉUÀÄ Îj",
            "Nudi01e",
            11.0,
            (0, 0, 200, 12),
            line_no=0,
            block_no=0,
            is_legacy=True,
        ),
    ]
    paragraphs = group_spans_into_paragraphs(spaced_spans)
    assert len(paragraphs) == 1
    merged = "".join(seg.text for seg in paragraphs[0])
    assert (
        conv.convert(merged).unicode_text
        == "ವಿಶ್ವಕನ್ನಡ ರಚನಾತ್ಮಕ ಅಧ್ಯಕ್ಷತೆಯಲ್ಲಿ ವಿದ್ವಾಂಸ ಲಕ್ಕಪ್ಪಗೌಡ ಹೆಗ್ಗುರಿ"
    )


def test_content_based_legacy_brh_nudi_detection_and_fallback() -> None:
    assert is_legacy_brh_nudi_text("azÀA§gÀ gÀºÀ¸Àå") is True
    assert is_legacy_brh_nudi_text("PÉ.¦. ¥ÀÇtðZÀAzÀæ vÉÃd¹é") is True
    assert is_legacy_brh_nudi_text("PÀ£ÀßqÀ ªÀÄvÀÄÛ ¸ÀA¸ÀÌøw E¯ÁSÉ") is True
    assert is_legacy_brh_nudi_text("CHIDAMBARA RAHASYA : A Novel Written by K.P. Tejasvi.") is False
    assert is_legacy_brh_nudi_text("Café résumé naïve façade château élève à Paris!") is False
    assert is_legacy_brh_nudi_text("Überstraße für größere Büros in München.") is False
    assert is_legacy_brh_nudi_text("El señor mañana estará aquí en España.") is False
    assert is_legacy_brh_nudi_text("ಚಿದಂಬರ ರಹಸ್ಯ ಕನ್ನಡ") is False

    class _FakeRect:
        width = 595.0
        height = 842.0

    class _FakePage:
        rect = _FakeRect()

        def get_text(self, mode: str, flags: int = 0) -> dict:
            return {
                "blocks": [
                    {
                        "type": 0,
                        "lines": [
                            {
                                "spans": [
                                    {
                                        "text": "CHIDAMBARA RAHASYA",
                                        "font": "TimesNewRoman",
                                        "size": 12.0,
                                        "bbox": (0.0, 0.0, 120.0, 12.0),
                                    }
                                ]
                            },
                            {
                                "spans": [
                                    {
                                        "text": "PÀ£ÀßqÀ ªÀÄvÀÄÛ ¸ÀA¸ÀÌøw E¯ÁSÉ",
                                        "font": "ABCDEF+UnknownLegacyFont",
                                        "size": 12.0,
                                        "bbox": (0.0, 20.0, 150.0, 32.0),
                                    }
                                ]
                            },
                        ],
                    }
                ]
            }

        def get_images(self, full: bool = False) -> list:
            return []

    inspected = inspect_page(_FakePage(), 2)
    assert inspected.route == PageRoute.LEGACY_MAP
    assert inspected.auto_detected_legacy_fonts == {"UnknownLegacyFont"}
    assert inspected.spans[0].is_legacy is False
    assert inspected.spans[1].is_legacy is True

    converted, unmapped = ConversionPipeline._convert_text(
        inspected.spans[1].font, inspected.spans[1].text, inspected.spans[1].is_legacy
    )
    assert converted == "ಕನ್ನಡ ಮತ್ತು ಸಂಸ್ಕೃತಿ ಇಲಾಖೆ"
    assert not unmapped
