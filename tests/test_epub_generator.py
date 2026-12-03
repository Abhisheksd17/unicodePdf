from pathlib import Path
import zipfile

from app.converters.registry import get_converter_for_font
from app.pdf.generator_epub import EpubPageSection, build_unicode_epub


def test_build_unicode_epub_preserves_kannada_losslessly(tmp_path: Path) -> None:
    conv = get_converter_for_font("BRHKannadaRN")
    assert conv is not None

    sample_legacy = (
        "MA¨ÉÊ£ÀÆgÀ E¥ÀàvÀÛgÀ £ÀAvÀgÀ ¥ÁægÀA¨sÀªÁUÀÄªÀ EzÀgÀ ªÀ¸ÀÄÛ, £À®ªÀvÀÛ£Á®ÄÌ £À®ªÀvÉÛöÊzÀgÀ "
        "¸ÀÄªÀiÁjUÉ ªÀÄÄVAiÀÄÄvÀÛzÉ. QæAiÉÄ zsÀªÀÄð²æÃ ªÀVðÃPÀgÀt ±ÀAPÀgï ¨ÉAUÀ¼ÀÆj£À"
    )
    unicode_text = conv.convert(sample_legacy).unicode_text
    assert (
        unicode_text
        == "ಒಂಬೈನೂರ ಇಪ್ಪತ್ತರ ನಂತರ ಪ್ರಾರಂಭವಾಗುವ ಇದರ ವಸ್ತು, ನಲವತ್ತನಾಲ್ಕು ನಲವತ್ತೈದರ "
        "ಸುಮಾರಿಗೆ ಮುಗಿಯುತ್ತದೆ. ಕ್ರಿಯೆ ಧರ್ಮಶ್ರೀ ವರ್ಗೀಕರಣ ಶಂಕರ್ ಬೆಂಗಳೂರಿನ"
    )

    epub_file = tmp_path / "out.epub"
    build_unicode_epub(
        [EpubPageSection(page_number=1, paragraphs=[unicode_text])],
        epub_file,
        title="ಗೃಹಭಂಗ",
    )
    assert epub_file.exists()

    with zipfile.ZipFile(epub_file, "r") as zf:
        names = zf.namelist()
        # EPUB spec requires mimetype to be the very first entry and uncompressed
        assert names[0] == "mimetype"
        assert zf.getinfo("mimetype").compress_type == zipfile.ZIP_STORED
        assert zf.read("mimetype") == b"application/epub+zip"
        assert "META-INF/container.xml" in names
        assert "OEBPS/content.opf" in names
        assert "OEBPS/nav.xhtml" in names
        chapter_xml = zf.read("OEBPS/chapter_0001.xhtml").decode("utf-8")
        assert unicode_text in chapter_xml
        assert "ಪ್ರಾರಂಭವಾಗುವ" in chapter_xml
        assert "ಧರ್ಮಶ್ರೀ" in chapter_xml
        assert "ವರ್ಗೀಕರಣ" in chapter_xml
        assert "ಶಂಕರ್ ಬೆಂಗಳೂರಿನ" in chapter_xml
