from datetime import datetime

from pydantic import BaseModel

from app.db.models import JobStatus, OutputMode


class UploadResponse(BaseModel):
    job_id: str
    status: JobStatus
    original_filename: str
    total_pages: int | None
    output_mode: OutputMode
    status_url: str
    download_url: str


class JobStatusResponse(BaseModel):
    job_id: str
    status: JobStatus
    original_filename: str
    total_pages: int | None
    processed_pages: int
    progress_percent: float
    output_mode: OutputMode
    detected_fonts: dict | None
    ocr_pages_count: int
    unmapped_chars_count: int
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    expires_at: datetime


class HealthResponse(BaseModel):
    status: str
    database: str
    storage_writable: bool
