from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.routes.health import health_check
from app.api.routes.pdf import download_converted_pdf, get_job_diagnostics, get_job_status
from app.core.config import get_settings
from app.db.models import Base, JobStatus, OutputMode, PageRoute
from app.db.repository import JobRepository
from app.main import create_app


def _make_session(tmp_path: Path):
    db_path = tmp_path / "api_test.db"
    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return Session()


def test_openapi_routes_registered() -> None:
    app = create_app()
    schema = app.openapi()
    paths = schema["paths"]
    assert "/health" in paths
    assert "/api/v1/pdf/upload" in paths
    assert "/api/v1/pdf/{job_id}/status" in paths
    assert "/api/v1/pdf/{job_id}/download" in paths
    assert "/api/v1/pdf/{job_id}/diagnostics" in paths


def test_health_and_job_status_download_endpoints(tmp_path: Path) -> None:
    settings = get_settings()
    settings.storage_dir = tmp_path / "storage"
    settings.storage_dir.mkdir(parents=True, exist_ok=True)

    db = _make_session(tmp_path)
    try:
        health = health_check(db=db)
        assert health.status == "ok"
        assert health.database == "ok"
        assert health.storage_writable is True

        # Missing job -> 404
        try:
            get_job_status("missing-id", db=db)
            raise AssertionError("Expected HTTPException 404")
        except HTTPException as exc:
            assert exc.status_code == 404

        job_id = "job-smoke-1"
        job_dir = settings.storage_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        in_file = job_dir / "input.pdf"
        out_file = job_dir / "output.pdf"
        minimal_pdf = b"%PDF-1.4\n%%EOF"
        in_file.write_bytes(minimal_pdf)

        JobRepository.create_job(
            db,
            job_id=job_id,
            original_filename="ಗೃಹಬಂಗ.pdf",
            file_size_bytes=len(minimal_pdf),
            total_pages=10,
            output_mode=OutputMode.REFLOWED.value,
            input_path=str(in_file),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
        )

        status_res = get_job_status(job_id, db=db)
        assert status_res.status == JobStatus.QUEUED
        assert status_res.progress_percent == 0.0

        # Before completion -> 409 Conflict
        try:
            download_converted_pdf(job_id, format="pdf", db=db)
            raise AssertionError("Expected HTTPException 409")
        except HTTPException as exc:
            assert exc.status_code == 409

        # After completion -> FileResponse pointing to output.pdf or output.epub
        out_file.write_bytes(minimal_pdf)
        epub_file = job_dir / "output.epub"
        epub_file.write_bytes(b"PK\x03\x04EPUB")
        JobRepository.record_page_result(
            db,
            job_id=job_id,
            page_number=1,
            route=PageRoute.LEGACY_MAP.value,
            fonts_used={"BRHKasturi": 4, "BRHKannadaRN": 100},
            ocr_confidence=None,
            unmapped_count=0,
            processing_ms=15,
        )
        JobRepository.mark_completed(
            db,
            job_id=job_id,
            output_path=str(out_file),
            total_pages=10,
            detected_fonts={"BRHKasturi": 4, "BRHKannadaRN": 100},
            ocr_pages_count=0,
            unmapped_chars_count=0,
        )

        completed_status = get_job_status(job_id, db=db)
        assert completed_status.status == JobStatus.COMPLETED
        assert completed_status.progress_percent == 100.0
        assert completed_status.epub_download_url == f"/api/v1/pdf/{job_id}/download?format=epub"

        diag = get_job_diagnostics(job_id, db=db)
        assert len(diag.pages) == 1
        assert diag.pages[0].route == PageRoute.LEGACY_MAP.value

        dl = download_converted_pdf(job_id, format="pdf", db=db)
        assert Path(dl.path) == out_file
        assert dl.media_type == "application/pdf"
        assert dl.filename == "ಗೃಹಬಂಗ_unicode.pdf"

        dl_epub = download_converted_pdf(job_id, format="epub", db=db)
        assert Path(dl_epub.path) == epub_file
        assert dl_epub.media_type == "application/epub+zip"
        assert dl_epub.filename == "ಗೃಹಬಂಗ_unicode.epub"
    finally:
        db.close()
