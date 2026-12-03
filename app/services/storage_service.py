from pathlib import Path
import shutil

from app.core.config import get_settings


class LocalStorageService:
    """Manages local filesystem folders for uploaded and converted PDFs."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or get_settings().storage_dir
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def job_dir(self, job_id: str) -> Path:
        path = self.base_dir / job_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def input_pdf_path(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "input.pdf"

    def output_pdf_path(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "output.pdf"

    def output_epub_path(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "output.epub"

    def delete_job_files(self, job_id: str) -> None:
        path = self.base_dir / job_id
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
