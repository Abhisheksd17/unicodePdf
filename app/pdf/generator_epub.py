"""Direct, lossless Unicode Kannada EPUB 3 generator using Python standard library."""

from dataclasses import dataclass
from datetime import datetime, timezone
import html
from pathlib import Path
import uuid
import zipfile


@dataclass
class EpubPageSection:
    page_number: int
    paragraphs: list[str]


def build_unicode_epub(
    pages: list[EpubPageSection],
    output_epub_path: Path,
    *,
    title: str,
    language: str = "kn",
    pages_per_chapter: int = 20,
) -> Path:
    """Create a valid EPUB 3 archive directly from NFC Unicode Kannada paragraphs."""
    output_epub_path.parent.mkdir(parents=True, exist_ok=True)
    book_uuid = str(uuid.uuid4())
    modified_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    safe_title = html.escape(title)

    # Group pages into clean readable chapters so EPUB readers load smoothly.
    chapters: list[tuple[str, str, list[EpubPageSection]]] = []
    for start in range(0, len(pages), pages_per_chapter):
        chunk = pages[start : start + pages_per_chapter]
        p_start = chunk[0].page_number
        p_end = chunk[-1].page_number
        filename = f"chapter_{len(chapters) + 1:04d}.xhtml"
        label = f"Pages {p_start}-{p_end}" if p_start != p_end else f"Page {p_start}"
        chapters.append((filename, label, chunk))

    container_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
        "  <rootfiles>\n"
        '    <rootfile full-path="OEBPS/content.opf" '
        'media-type="application/oebps-package+xml"/>\n'
        "  </rootfiles>\n"
        "</container>\n"
    )

    stylesheet_css = (
        "body { font-family: 'Noto Sans Kannada', 'Noto Serif Kannada', sans-serif; "
        "line-height: 1.7; margin: 1em; }\n"
        "p { margin: 0 0 0.8em 0; text-align: left; }\n"
    )

    manifest_items = [
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="css" href="styles.css" media-type="text/css"/>',
    ]
    spine_items: list[str] = []
    nav_links: list[str] = []

    for idx, (fname, label, _chunk) in enumerate(chapters, start=1):
        item_id = f"chap_{idx:04d}"
        manifest_items.append(
            f'<item id="{item_id}" href="{fname}" media-type="application/xhtml+xml"/>'
        )
        spine_items.append(f'<itemref idref="{item_id}"/>')
        nav_links.append(f'<li><a href="{fname}">{html.escape(label)}</a></li>')

    content_opf = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid">\n'
        '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
        f'    <dc:identifier id="bookid">urn:uuid:{book_uuid}</dc:identifier>\n'
        f"    <dc:title>{safe_title}</dc:title>\n"
        f"    <dc:language>{html.escape(language)}</dc:language>\n"
        f'    <meta property="dcterms:modified">{modified_iso}</meta>\n'
        "  </metadata>\n"
        "  <manifest>\n    "
        + "\n    ".join(manifest_items)
        + "\n  </manifest>\n"
        "  <spine>\n    "
        + "\n    ".join(spine_items)
        + "\n  </spine>\n"
        "</package>\n"
    )

    nav_xhtml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE html>\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="{html.escape(language)}">\n'
        "<head><meta charset=\"utf-8\"/><title>Navigation</title></head>\n"
        "<body>\n"
        '  <nav epub:type="toc" id="toc">\n'
        f"    <h1>{safe_title}</h1>\n"
        f"    <ol>{''.join(nav_links)}</ol>\n"
        "  </nav>\n"
        "</body>\n</html>\n"
    )

    with zipfile.ZipFile(output_epub_path, "w") as zf:
        # EPUB spec requires 'mimetype' to be first and uncompressed (ZIP_STORED)
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr(
            "META-INF/container.xml", container_xml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED
        )
        zf.writestr(
            "OEBPS/styles.css", stylesheet_css.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED
        )
        zf.writestr(
            "OEBPS/content.opf", content_opf.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED
        )
        zf.writestr(
            "OEBPS/nav.xhtml", nav_xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED
        )

        for fname, label, chunk in chapters:
            body_parts: list[str] = []
            for page_sec in chunk:
                for para in page_sec.paragraphs:
                    cleaned = para.strip()
                    if cleaned:
                        body_parts.append(f"<p>{html.escape(cleaned)}</p>")
            chapter_xhtml = (
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                "<!DOCTYPE html>\n"
                f'<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{html.escape(language)}">\n'
                f'<head><meta charset="utf-8"/><title>{html.escape(label)}</title>'
                '<link rel="stylesheet" type="text/css" href="styles.css"/></head>\n'
                f"<body>{''.join(body_parts)}</body>\n</html>\n"
            )
            zf.writestr(
                f"OEBPS/{fname}", chapter_xhtml.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED
            )

    return output_epub_path
