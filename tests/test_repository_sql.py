from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models import Base, JobStatus, OutputMode, PageRoute
from app.db.repository import JobRepository


def _make_test_session(tmp_path: Path):
    db_file = tmp_path / "test_jobs.db"
    engine = create_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return Session()


def test_job_repository_lifecycle(tmp_path: Path) -> None:
    db = _make_test_session(tmp_path)
    try:
        expires = datetime.now(timezone.utc) + timedelta(hours=24)
        created = JobRepository.create_job(
            db,
            job_id="job-1",
            original_filename="ಗೃಹಬಂಗ.pdf",
            file_size_bytes=854987,
            total_pages=208,
            output_mode=OutputMode.REFLOWED.value,
            input_path=str(tmp_path / "input.pdf"),
            expires_at=expires,
        )
        assert created.status == JobStatus.QUEUED.value

        claimed = JobRepository.claim_next_job(db, worker_id="localhost-worker-1")
        assert claimed is not None
        assert claimed.id == "job-1"
        assert claimed.status == JobStatus.PROCESSING.value
        assert claimed.attempts == 1

        # Second claim should find no remaining queued job
        assert JobRepository.claim_next_job(db, worker_id="localhost-worker-2") is None

        JobRepository.record_page_result(
            db,
            job_id="job-1",
            page_number=1,
            route=PageRoute.LEGACY_MAP.value,
            fonts_used={"BRHKasturi": 20, "BRHKannadaRN": 150},
            ocr_confidence=None,
            unmapped_count=0,
            processing_ms=42,
        )
        JobRepository.log_unmapped_sequences(
            db,
            job_id="job-1",
            page_number=1,
            font_name="BRHKannadaRN",
            sequences={"ö": 2},
            context_snippet="£À®ªÀvÉÛöÊzÀgÀ",
        )
        JobRepository.mark_completed(
            db,
            job_id="job-1",
            output_path=str(tmp_path / "output.pdf"),
            total_pages=208,
            detected_fonts={"BRHKasturi": 4, "BRHKannadaRN": 23997},
            ocr_pages_count=0,
            unmapped_chars_count=2,
        )

        refreshed = JobRepository.get_job(db, "job-1")
        assert refreshed is not None
        assert refreshed.status == JobStatus.COMPLETED.value
        assert refreshed.processed_pages == 208
        assert refreshed.unmapped_chars_count == 2
    finally:
        db.close()
