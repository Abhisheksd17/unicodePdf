import argparse
from dataclasses import dataclass
import html
import inspect
from pathlib import Path
import subprocess
import sys


@dataclass
class RenderedPageContent:
    page_number: int
    width_pt: float
    height_pt: float
    paragraphs: list[str]
    positioned_blocks: list[tuple[float, float, float, str]] | None = None


def build_batch_html(
    pages: list[RenderedPageContent], *, layout_preserving: bool = False
) -> str:
    """Render a batch of converted Unicode Kannada pages to HTML for WeasyPrint."""
    css = """
    @page {
        size: A4;
        margin: 18mm 16mm;
    }
    body {
        font-family: "Noto Sans Kannada", "Lohit Kannada", "Noto Serif Kannada", sans-serif;
        font-size: 11.5pt;
        line-height: 1.65;
        color: #111111;
    }
    .pdf-page {
        page-break-after: always;
    }
    .pdf-page:last-child {
        page-break-after: auto;
    }
    p {
        margin: 0 0 8pt 0;
        text-align: left;
    }
    .abs-page {
        position: relative;
        page-break-after: always;
    }
    .abs-page:last-child {
        page-break-after: auto;
    }
    .abs-block {
        position: absolute;
        white-space: pre-wrap;
    }
    """

    sections: list[str] = []
    for page in pages:
        if layout_preserving and page.positioned_blocks:
            inner = []
            for x0, y0, size, text in page.positioned_blocks:
                escaped = html.escape(text)
                inner.append(
                    f'<div class="abs-block" style="left:{x0:.1f}pt;top:{y0:.1f}pt;'
                    f'font-size:{size:.1f}pt;">{escaped}</div>'
                )
            sections.append(
                f'<section class="abs-page" style="width:{page.width_pt:.1f}pt;'
                f'height:{page.height_pt:.1f}pt;">{"".join(inner)}</section>'
            )
        else:
            p_html = "".join(f"<p>{html.escape(p)}</p>" for p in page.paragraphs if p.strip())
            sections.append(f'<section class="pdf-page">{p_html}</section>')

    return (
        "<!DOCTYPE html><html lang='kn'><head><meta charset='utf-8'>"
        f"<style>{css}</style></head><body>{''.join(sections)}</body></html>"
    )


def _render_html_in_process(html_content: str, output_pdf_path: Path) -> None:
    try:
        from weasyprint import HTML
    except ImportError as exc:
        raise RuntimeError(
            "WeasyPrint is not installed. Run inside Docker or install weasyprint."
        ) from exc

    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    doc = HTML(string=html_content)
    write_kwargs: dict = {}
    if "full_fonts" in inspect.signature(doc.write_pdf).parameters:
        # Embed full font tables instead of aggressive subsetting to reduce ToUnicode losses
        write_kwargs["full_fonts"] = True
    doc.write_pdf(str(output_pdf_path), **write_kwargs)


def render_html_batch_to_pdf(
    html_content: str,
    output_pdf_path: Path,
    *,
    isolate_subprocess: bool = False,
) -> None:
    """Render HTML containing Unicode Kannada to PDF using WeasyPrint (Pango + HarfBuzz)."""
    if not isolate_subprocess:
        _render_html_in_process(html_content, output_pdf_path)
        return

    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_html = output_pdf_path.with_suffix(".html")
    tmp_html.write_text(html_content, encoding="utf-8")
    try:
        res = subprocess.run(
            [
                sys.executable,
                "-m",
                "app.pdf.generator_weasyprint",
                "--html-path",
                str(tmp_html),
                "--pdf-path",
                str(output_pdf_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(
                f"WeasyPrint batch render failed (exit={res.returncode}): {res.stderr.strip()}"
            )
    finally:
        tmp_html.unlink(missing_ok=True)


def merge_pdf_parts(part_paths: list[Path], final_output_path: Path) -> None:
    """Merge batch PDFs sequentially with PyMuPDF and delete intermediate files."""
    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("PyMuPDF (fitz) is required to merge PDF batches.") from exc

    merged = fitz.open()
    try:
        for part in part_paths:
            with fitz.open(part) as src:
                merged.insert_pdf(src)
        merged.save(str(final_output_path), deflate=True, garbage=3)
    finally:
        merged.close()
        for part in part_paths:
            if part.exists():
                part.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Render single HTML batch to PDF")
    parser.add_argument("--html-path", required=True, type=Path)
    parser.add_argument("--pdf-path", required=True, type=Path)
    args = parser.parse_args()
    _render_html_in_process(args.html_path.read_text(encoding="utf-8"), args.pdf_path)
