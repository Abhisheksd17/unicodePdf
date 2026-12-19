from collections import Counter
import gc
import logging
from pathlib import Path
import time

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.converters.nudi import NudiConverter
from app.converters.registry import get_converter_for_font
from app.db.models import Job, OutputMode, PageRoute
from app.db.repository import JobRepository
from app.ocr.tesseract_engine import run_kannada_ocr_on_page
from app.pdf.generator_epub import EpubPageSection, build_unicode_epub
from app.pdf.generator_weasyprint import (
    RenderedPageContent,
    build_batch_html,
    merge_pdf_parts,
    render_html_batch_to_pdf,
)
from app.pdf.inspector import InspectedPage, contains_kannada_unicode, inspect_page
from app.pdf.layout_reconstructor import group_spans_into_paragraphs
from app.pdf.validator import verify_output_pdf_unicode
from app.services.storage_service import LocalStorageService

logger = logging.getLogger(__name__)
_FALLBACK_LEGACY_CONVERTER = NudiConverter()


class ConversionPipeline:
    """Runs page-by-page inspection, legacy/OCR conversion, and chunked PDF generation."""

    def __init__(self, db: Session, storage: LocalStorageService | None = None) -> None:
        self.db = db
        self.settings = get_settings()
        self.storage = storage or LocalStorageService(self.settings.storage_dir)

    def run(self, job: Job) -> Path:
        try:
            import fitz
        except ImportError as exc:
            raise RuntimeError("PyMuPDF (fitz) is required to run conversions.") from exc

        input_path = Path(job.input_path)
        output_path = self.storage.output_pdf_path(job.id)
        layout_preserving = job.output_mode == OutputMode.LAYOUT_PRESERVING.value

        doc = fitz.open(str(input_path))
        total_pages = doc.page_count
        JobRepository.update_progress(
            self.db, job_id=job.id, processed_pages=0, total_pages=total_pages
        )
        detected_fonts: Counter[str] = Counter()
        ocr_pages = 0
        total_unmapped = 0
        part_paths: list[Path] = []
        batch_pages: list[RenderedPageContent] = []
        epub_pages: list[EpubPageSection] = []
        batch_index = 0

        try:
            garbled_unicode_fonts, legacy_fonts = self._detect_document_font_hints(doc)
            if garbled_unicode_fonts:
                logger.info(
                    "Job %s detected broken /ToUnicode Kannada fonts; routing matching pages to OCR: %s",
                    job.id,
                    sorted(garbled_unicode_fonts),
                )
            if legacy_fonts:
                logger.info(
                    "Job %s auto-detected legacy BRH/Nudi fonts by content: %s",
                    job.id,
                    sorted(legacy_fonts),
                )

            for idx in range(total_pages):
                page_no = idx + 1
                t0 = time.perf_counter()
                inspected = inspect_page(
                    doc[idx],
                    page_no,
                    min_char_threshold=self.settings.ocr_min_char_threshold,
                    forced_ocr_fonts=garbled_unicode_fonts,
                    forced_legacy_fonts=legacy_fonts,
                )
                detected_fonts.update(inspected.font_counts)

                rendered, page_unmapped, ocr_conf = self._process_single_page(
                    doc[idx],
                    inspected,
                    job_id=job.id,
                    layout_preserving=layout_preserving,
                    ocr_pages_so_far=ocr_pages,
                )
                if inspected.route == PageRoute.OCR:
                    ocr_pages += 1
                total_unmapped += page_unmapped

                elapsed_ms = int((time.perf_counter() - t0) * 1000)
                JobRepository.record_page_result(
                    self.db,
                    job_id=job.id,
                    page_number=page_no,
                    route=inspected.route.value,
                    fonts_used=dict(inspected.font_counts),
                    ocr_confidence=ocr_conf,
                    unmapped_count=page_unmapped,
                    processing_ms=elapsed_ms,
                )

                batch_pages.append(rendered)
                epub_paras = (
                    rendered.paragraphs
                    if rendered.paragraphs
                    else [blk[3] for blk in (rendered.positioned_blocks or []) if blk[3].strip()]
                )
                epub_pages.append(EpubPageSection(page_number=page_no, paragraphs=epub_paras))
                if len(batch_pages) >= self.settings.pdf_batch_pages or page_no == total_pages:
                    batch_index += 1
                    part_path = self.storage.job_dir(job.id) / f"part_{batch_index:04d}.pdf"
                    html_doc = build_batch_html(batch_pages, layout_preserving=layout_preserving)
                    render_html_batch_to_pdf(
                        html_doc,
                        part_path,
                        isolate_subprocess=self.settings.low_memory_mode,
                    )
                    part_paths.append(part_path)
                    batch_pages.clear()
                    fitz.TOOLS.store_shrink(100)
                    gc.collect()

                JobRepository.update_progress(
                    self.db,
                    job_id=job.id,
                    processed_pages=page_no,
                    ocr_pages_count=ocr_pages,
                    unmapped_chars_count=total_unmapped,
                )
        finally:
            doc.close()

        merge_pdf_parts(part_paths, output_path)
        epub_path = self.storage.output_epub_path(job.id)
        build_unicode_epub(
            epub_pages,
            epub_path,
            title=Path(job.original_filename).stem,
        )
        validation = verify_output_pdf_unicode(output_path)
        logger.info("Job %s completed. PDF validation: %s | EPUB: %s", job.id, validation, epub_path)

        JobRepository.mark_completed(
            self.db,
            job_id=job.id,
            output_path=str(output_path),
            total_pages=total_pages,
            detected_fonts=dict(detected_fonts),
            ocr_pages_count=ocr_pages,
            unmapped_chars_count=total_unmapped,
        )
        return output_path

    def _detect_document_font_hints(self, doc) -> tuple[set[str], set[str]]:
        """Pre-scan pages for broken Kannada Unicode fonts and unnamed BRH/Nudi legacy fonts."""
        garbled_fonts: set[str] = set()
        legacy_fonts: set[str] = set()
        for idx in range(doc.page_count):
            inspected = inspect_page(
                doc[idx], idx + 1, min_char_threshold=self.settings.ocr_min_char_threshold
            )
            legacy_fonts.update(inspected.auto_detected_legacy_fonts)
            if not inspected.has_garbled_unicode:
                continue
            for span in inspected.spans:
                if not span.is_legacy and contains_kannada_unicode(span.text):
                    garbled_fonts.add(span.font)
        return garbled_fonts, legacy_fonts

    def _process_single_page(
        self,
        raw_page,
        inspected: InspectedPage,
        *,
        job_id: str,
        layout_preserving: bool,
        ocr_pages_so_far: int = 0,
    ) -> tuple[RenderedPageContent, int, float | None]:
        if inspected.route == PageRoute.OCR:
            if not self.settings.ocr_enabled:
                raise RuntimeError(
                    f"Page {inspected.page_number} is scanned and requires OCR, "
                    "which is disabled on this server (OCR_ENABLED=false)."
                )
            if self.settings.ocr_max_pages > 0 and ocr_pages_so_far >= self.settings.ocr_max_pages:
                raise RuntimeError(
                    f"Scanned OCR page limit ({self.settings.ocr_max_pages}) exceeded on low-memory tier."
                )
            ocr_res = run_kannada_ocr_on_page(
                raw_page,
                dpi=self.settings.ocr_dpi,
                low_memory=self.settings.low_memory_mode,
            )
            paragraphs = [p for p in ocr_res.text.splitlines() if p.strip()]
            return (
                RenderedPageContent(
                    page_number=inspected.page_number,
                    width_pt=inspected.width,
                    height_pt=inspected.height,
                    paragraphs=paragraphs,
                ),
                0,
                ocr_res.mean_confidence,
            )

        page_unmapped_total = 0
        unmapped_by_font: dict[str, Counter[str]] = {}

        if layout_preserving:
            positioned_blocks: list[tuple[float, float, float, str]] = []
            for span in inspected.spans:
                converted_text, span_unmapped = self._convert_text(span.font, span.text, span.is_legacy)
                if span_unmapped:
                    page_unmapped_total += sum(span_unmapped.values())
                    unmapped_by_font.setdefault(span.font, Counter()).update(span_unmapped)
                positioned_blocks.append((span.bbox[0], span.bbox[1], span.size, converted_text))
            self._flush_unmapped(job_id, inspected.page_number, unmapped_by_font)
            return (
                RenderedPageContent(
                    page_number=inspected.page_number,
                    width_pt=inspected.width,
                    height_pt=inspected.height,
                    paragraphs=[],
                    positioned_blocks=positioned_blocks,
                ),
                page_unmapped_total,
                None,
            )

        paragraphs_segments = group_spans_into_paragraphs(inspected.spans)
        paragraphs_unicode: list[str] = []
        for segments in paragraphs_segments:
            parts: list[str] = []
            for seg in segments:
                converted_text, seg_unmapped = self._convert_text(seg.font, seg.text, seg.is_legacy)
                if seg_unmapped:
                    page_unmapped_total += sum(seg_unmapped.values())
                    unmapped_by_font.setdefault(seg.font, Counter()).update(seg_unmapped)
                parts.append(converted_text)
            paragraphs_unicode.append("".join(parts))

        self._flush_unmapped(job_id, inspected.page_number, unmapped_by_font)
        return (
            RenderedPageContent(
                page_number=inspected.page_number,
                width_pt=inspected.width,
                height_pt=inspected.height,
                paragraphs=paragraphs_unicode,
            ),
            page_unmapped_total,
            None,
        )

    @staticmethod
    def _convert_text(font_name: str, text: str, is_legacy: bool) -> tuple[str, Counter[str]]:
        if not is_legacy:
            return text, Counter()
        converter = get_converter_for_font(font_name)
        if converter is None:
            # Content-based fallback for unnamed legacy BRH/Nudi WinAnsi fonts
            converter = _FALLBACK_LEGACY_CONVERTER
        res = converter.convert(text)
        return res.unicode_text, res.unmapped_tokens

    def _flush_unmapped(
        self, job_id: str, page_number: int, unmapped_by_font: dict[str, Counter[str]]
    ) -> None:
        for font_name, counts in unmapped_by_font.items():
            JobRepository.log_unmapped_sequences(
                self.db,
                job_id=job_id,
                page_number=page_number,
                font_name=font_name,
                sequences=dict(counts),
            )
