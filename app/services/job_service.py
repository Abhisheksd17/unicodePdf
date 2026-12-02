from datetime import datetime, timedelta, timezone
from pathlib import Path
import uuid

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Job, OutputMode
from app.db.repository import JobRepository
from app.services.storage_service import LocalStorageService

_PDF_MAGIC = b"%PDF-"
_CHUNK_SIZE = 1024 * 1024  # 1 MiB streaming upload chunks


class JobService:
    """Validates uploaded PDFs, writes them to local storage, and queues MySQL jobs."""

    def __init__(self, storage: LocalStorageService | None = None) -> None:
        self.settings = get_settings()
        self.storage = storage or LocalStorageService(self.settings.storage_dir)

    async def enqueue_upload(
        self,
        db: Session,
        *,
        upload_file: UploadFile,
        output_mode: OutputMode = OutputMode.REFLOWED,
    ) -> Job:
        filename = Path(upload_file.filename or "document.pdf").name
        if not filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only .pdf files are supported.",
            )

        job_id = str(uuid.uuid4())
        input_path = self.storage.input_pdf_path(job_id)

        total_bytes = 0
        first_chunk = True
        try:
            with input_path.open("wb") as out:
                while True:
                    chunk = await upload_file.read(_CHUNK_SIZE)
                    if not chunk:
                        break
                    if first_chunk:
                        if not chunk.startswith(_PDF_MAGIC):
                            raise HTTPException(
                                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                                detail="Uploaded file does not have a valid PDF header.",
                            )
                        first_chunk = False
                    total_bytes += len(chunk)
                    if total_bytes > self.settings.max_upload_bytes:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail=f"File exceeds {self.settings.max_upload_mb} MB limit.",
                        )
                    out.write(chunk)

            if total_bytes == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Uploaded PDF is empty.",
                )

            total_pages = self._inspect_page_count(input_path)
        except Exception:
            self.storage.delete_job_files(job_id)
            raise

        expires_at = datetime.now(timezone.utc) + timedelta(hours=self.settings.job_ttl_hours)
        return JobRepository.create_job(
            db,
            job_id=job_id,
            original_filename=filename,
            file_size_bytes=total_bytes,
            total_pages=total_pages,
            output_mode=output_mode.value,
            input_path=str(input_path),
            expires_at=expires_at,
        )

    @staticmethod
    def _inspect_page_count(pdf_path: Path) -> int | None:
        try:
            import fitz
        except ImportError:
            return None

        try:
            with fitz.open(str(pdf_path)) as doc:
                if doc.needs_pass:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail="Encrypted PDFs are not supported.",
                    )
                if doc.page_count == 0:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail="PDF contains 0 pages.",
                    )
                return doc.page_count
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid or unreadable PDF structure: {exc}",
            ) from exc
