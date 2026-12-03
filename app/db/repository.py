from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models import Job, JobPage, JobStatus, UnmappedGlyphLog


class JobRepository:
    """Data-access layer for conversion jobs, page metrics, and worker locking."""

    @staticmethod
    def create_job(
        db: Session,
        *,
        job_id: str,
        original_filename: str,
        file_size_bytes: int,
        total_pages: int | None,
        output_mode: str,
        input_path: str,
        expires_at: datetime,
    ) -> Job:
        job = Job(
            id=job_id,
            original_filename=original_filename,
            file_size_bytes=file_size_bytes,
            total_pages=total_pages,
            output_mode=output_mode,
            status=JobStatus.QUEUED.value,
            input_path=input_path,
            expires_at=expires_at,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    @staticmethod
    def get_job(db: Session, job_id: str) -> Job | None:
        return db.get(Job, job_id)

    @staticmethod
    def claim_next_job(db: Session, worker_id: str) -> Job | None:
        """Atomically claim the oldest QUEUED job across MySQL 5.7/8.0, MariaDB, and SQLite."""
        row = db.execute(
            select(Job.id)
            .where(Job.status == JobStatus.QUEUED.value)
            .order_by(Job.created_at.asc())
            .limit(1)
        ).first()
        if row is None:
            return None

        job_id = row[0]
        now = datetime.now(timezone.utc)
        result = db.execute(
            update(Job)
            .where(Job.id == job_id, Job.status == JobStatus.QUEUED.value)
            .values(
                status=JobStatus.PROCESSING.value,
                worker_id=worker_id,
                started_at=now,
                attempts=Job.attempts + 1,
            )
        )
        db.commit()
        if result.rowcount != 1:
            return None
        return db.get(Job, job_id)

    @staticmethod
    def recover_stale_jobs(
        db: Session, *, stale_minutes: int = 30, max_attempts: int = 3
    ) -> int:
        """Re-queue interrupted PROCESSING jobs after worker crash or restart."""
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=stale_minutes)
        stale_jobs = db.execute(
            select(Job).where(
                Job.status == JobStatus.PROCESSING.value,
                Job.started_at.is_not(None),
                Job.started_at < cutoff,
            )
        ).scalars().all()

        updated = 0
        for job in stale_jobs:
            if job.attempts < max_attempts:
                job.status = JobStatus.QUEUED.value
                job.worker_id = None
            else:
                job.status = JobStatus.FAILED.value
                job.error_message = "Exceeded max processing attempts after interrupted runs."
                job.completed_at = datetime.now(timezone.utc)
            updated += 1

        if updated:
            db.commit()
        return updated

    @staticmethod
    def update_progress(
        db: Session,
        *,
        job_id: str,
        processed_pages: int,
        total_pages: int | None = None,
        ocr_pages_count: int | None = None,
        unmapped_chars_count: int | None = None,
    ) -> None:
        values: dict = {"processed_pages": processed_pages}
        if total_pages is not None:
            values["total_pages"] = total_pages
        if ocr_pages_count is not None:
            values["ocr_pages_count"] = ocr_pages_count
        if unmapped_chars_count is not None:
            values["unmapped_chars_count"] = unmapped_chars_count

        db.execute(update(Job).where(Job.id == job_id).values(**values))
        db.commit()

    @staticmethod
    def record_page_result(
        db: Session,
        *,
        job_id: str,
        page_number: int,
        route: str,
        fonts_used: dict | None,
        ocr_confidence: float | None,
        unmapped_count: int,
        processing_ms: int,
    ) -> None:
        page_row = db.get(JobPage, (job_id, page_number))
        if page_row is None:
            page_row = JobPage(
                job_id=job_id,
                page_number=page_number,
                route=route,
                fonts_used=fonts_used,
                ocr_confidence=ocr_confidence,
                unmapped_count=unmapped_count,
                processing_ms=processing_ms,
            )
            db.add(page_row)
        else:
            page_row.route = route
            page_row.fonts_used = fonts_used
            page_row.ocr_confidence = ocr_confidence
            page_row.unmapped_count = unmapped_count
            page_row.processing_ms = processing_ms
        db.commit()

    @staticmethod
    def log_unmapped_sequences(
        db: Session,
        *,
        job_id: str,
        page_number: int,
        font_name: str,
        sequences: dict[str, int],
        context_snippet: str | None = None,
    ) -> None:
        if not sequences:
            return
        for raw_seq, count in sequences.items():
            db.add(
                UnmappedGlyphLog(
                    job_id=job_id,
                    page_number=page_number,
                    font_name=font_name,
                    raw_sequence=raw_seq[:128],
                    context_snippet=context_snippet[:512] if context_snippet else None,
                    occurrences=count,
                )
            )
        db.commit()

    @staticmethod
    def mark_completed(
        db: Session,
        *,
        job_id: str,
        output_path: str,
        total_pages: int,
        detected_fonts: dict,
        ocr_pages_count: int,
        unmapped_chars_count: int,
    ) -> None:
        db.execute(
            update(Job)
            .where(Job.id == job_id)
            .values(
                status=JobStatus.COMPLETED.value,
                output_path=output_path,
                total_pages=total_pages,
                processed_pages=total_pages,
                detected_fonts=detected_fonts,
                ocr_pages_count=ocr_pages_count,
                unmapped_chars_count=unmapped_chars_count,
                completed_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

    @staticmethod
    def mark_failed(db: Session, *, job_id: str, error_message: str) -> None:
        db.execute(
            update(Job)
            .where(Job.id == job_id)
            .values(
                status=JobStatus.FAILED.value,
                error_message=error_message[:4000],
                completed_at=datetime.now(timezone.utc),
            )
        )
        db.commit()

    @staticmethod
    def find_expired_jobs(db: Session) -> list[Job]:
        now = datetime.now(timezone.utc)
        return (
            db.execute(select(Job).where(Job.expires_at < now)).scalars().all()
        )

    @staticmethod
    def delete_job(db: Session, job_id: str) -> None:
        job = db.get(Job, job_id)
        if job:
            db.delete(job)
            db.commit()

    @staticmethod
    def get_job_pages(db: Session, job_id: str) -> list[JobPage]:
        return (
            db.execute(
                select(JobPage)
                .where(JobPage.job_id == job_id)
                .order_by(JobPage.page_number.asc())
            )
            .scalars()
            .all()
        )

    @staticmethod
    def get_unmapped_logs(db: Session, job_id: str) -> list[UnmappedGlyphLog]:
        return (
            db.execute(
                select(UnmappedGlyphLog)
                .where(UnmappedGlyphLog.job_id == job_id)
                .order_by(UnmappedGlyphLog.occurrences.desc(), UnmappedGlyphLog.page_number.asc())
            )
            .scalars()
            .all()
        )
