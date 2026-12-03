from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.schemas import (
    JobDiagnosticsResponse,
    JobStatusResponse,
    PageDiagnosticItem,
    UnmappedGlyphItem,
    UploadResponse,
)
from app.db.models import JobStatus, OutputMode
from app.db.repository import JobRepository
from app.db.session import get_db
from app.services.job_service import JobService
from app.services.storage_service import LocalStorageService

router = APIRouter(prefix="/api/v1/pdf", tags=["pdf"])


@router.post(
    "/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_pdf(
    file: UploadFile = File(...),
    output_mode: OutputMode = Form(OutputMode.REFLOWED),
    db: Session = Depends(get_db),
) -> UploadResponse:
    service = JobService()
    job = await service.enqueue_upload(db, upload_file=file, output_mode=output_mode)
    return UploadResponse(
        job_id=job.id,
        status=JobStatus(job.status),
        original_filename=job.original_filename,
        total_pages=job.total_pages,
        output_mode=OutputMode(job.output_mode),
        status_url=f"/api/v1/pdf/{job.id}/status",
        download_url=f"/api/v1/pdf/{job.id}/download",
        epub_download_url=f"/api/v1/pdf/{job.id}/download?format=epub",
    )


@router.get("/{job_id}/status", response_model=JobStatusResponse)
def get_job_status(job_id: str, db: Session = Depends(get_db)) -> JobStatusResponse:
    job = JobRepository.get_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    total = job.total_pages or 0
    progress = round((job.processed_pages / total) * 100.0, 2) if total > 0 else 0.0
    return JobStatusResponse(
        job_id=job.id,
        status=JobStatus(job.status),
        original_filename=job.original_filename,
        total_pages=job.total_pages,
        processed_pages=job.processed_pages,
        progress_percent=progress,
        output_mode=OutputMode(job.output_mode),
        detected_fonts=job.detected_fonts,
        ocr_pages_count=job.ocr_pages_count,
        unmapped_chars_count=job.unmapped_chars_count,
        error_message=job.error_message,
        created_at=job.created_at,
        started_at=job.started_at,
        completed_at=job.completed_at,
        expires_at=job.expires_at,
        epub_download_url=f"/api/v1/pdf/{job.id}/download?format=epub",
    )


@router.get("/{job_id}/download")
def download_converted_pdf(
    job_id: str,
    format: Literal["pdf", "epub"] = Query("pdf"),
    db: Session = Depends(get_db),
) -> FileResponse:
    job = JobRepository.get_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    if job.status != JobStatus.COMPLETED.value:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Converted output is not ready yet (current status: {job.status}).",
        )

    stem = Path(job.original_filename).stem
    if format == "epub":
        epub_path = (
            Path(job.output_path).with_name("output.epub")
            if job.output_path
            else LocalStorageService().output_epub_path(job_id)
        )
        if not epub_path.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Converted EPUB artifact no longer exists on disk.",
            )
        return FileResponse(
            path=str(epub_path),
            media_type="application/epub+zip",
            filename=f"{stem}_unicode.epub",
        )

    if not job.output_path or not Path(job.output_path).exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Converted PDF artifact no longer exists on disk.",
        )

    return FileResponse(
        path=job.output_path,
        media_type="application/pdf",
        filename=f"{stem}_unicode.pdf",
    )


@router.get("/{job_id}/diagnostics", response_model=JobDiagnosticsResponse)
def get_job_diagnostics(job_id: str, db: Session = Depends(get_db)) -> JobDiagnosticsResponse:
    job = JobRepository.get_job(db, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    pages = [
        PageDiagnosticItem(
            page_number=p.page_number,
            route=p.route,
            fonts_used=p.fonts_used,
            ocr_confidence=float(p.ocr_confidence) if p.ocr_confidence is not None else None,
            unmapped_count=p.unmapped_count,
            processing_ms=p.processing_ms,
        )
        for p in JobRepository.get_job_pages(db, job_id)
    ]
    unmapped = [
        UnmappedGlyphItem(
            page_number=u.page_number,
            font_name=u.font_name,
            raw_sequence=u.raw_sequence,
            context_snippet=u.context_snippet,
            occurrences=u.occurrences,
        )
        for u in JobRepository.get_unmapped_logs(db, job_id)
    ]
    return JobDiagnosticsResponse(
        job_id=job.id,
        status=JobStatus(job.status),
        total_pages=job.total_pages,
        unmapped_chars_count=job.unmapped_chars_count,
        pages=pages,
        unmapped_logs=unmapped,
    )
