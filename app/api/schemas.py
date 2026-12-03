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
    epub_download_url: str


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
    epub_download_url: str


class PageDiagnosticItem(BaseModel):
    page_number: int
    route: str
    fonts_used: dict | None
    ocr_confidence: float | None
    unmapped_count: int
    processing_ms: int | None


class UnmappedGlyphItem(BaseModel):
    page_number: int
    font_name: str
    raw_sequence: str
    context_snippet: str | None
    occurrences: int


class JobDiagnosticsResponse(BaseModel):
    job_id: str
    status: JobStatus
    total_pages: int | None
    unmapped_chars_count: int
    pages: list[PageDiagnosticItem]
    unmapped_logs: list[UnmappedGlyphItem]


class HealthResponse(BaseModel):
    status: str
    database: str
    storage_writable: bool
