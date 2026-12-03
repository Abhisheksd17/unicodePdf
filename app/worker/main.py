import logging
import os
import signal
import socket
import subprocess
import sys
import threading
import time

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.models import JobStatus
from app.db.repository import JobRepository
from app.db.session import SessionLocal
from app.services.storage_service import LocalStorageService

logger = logging.getLogger(__name__)


def cleanup_expired_jobs(storage: LocalStorageService) -> int:
    db = SessionLocal()
    try:
        expired = JobRepository.find_expired_jobs(db)
        for job in expired:
            storage.delete_job_files(job.id)
            JobRepository.delete_job(db, job.id)
        return len(expired)
    finally:
        db.close()


def _ensure_failed_on_crash(job_id: str, returncode: int, stderr_text: str) -> None:
    db = SessionLocal()
    try:
        job = JobRepository.get_job(db, job_id)
        if job and job.status == JobStatus.PROCESSING.value:
            msg = stderr_text.strip() or f"Worker subprocess exited unexpectedly with code {returncode}."
            JobRepository.mark_failed(db, job_id=job_id, error_message=msg)
    finally:
        db.close()


def run_worker_loop(
    stop_event: threading.Event | None = None,
    *,
    install_signals: bool = True,
) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    storage = LocalStorageService(settings.storage_dir)
    worker_id = f"{socket.gethostname()}-{os.getpid()}"
    stop = stop_event or threading.Event()

    if install_signals:
        def _handle_signal(signum, _frame) -> None:
            logger.info("Received signal %s; shutting down after current job.", signum)
            stop.set()

        signal.signal(signal.SIGINT, _handle_signal)
        signal.signal(signal.SIGTERM, _handle_signal)

    try:
        db = SessionLocal()
        try:
            recovered = JobRepository.recover_stale_jobs(
                db, max_attempts=settings.worker_max_attempts
            )
            if recovered:
                logger.info("Recovered %d stale job(s) on startup.", recovered)
        finally:
            db.close()
    except Exception:
        logger.exception("Worker startup recovery failed; check MySQL connection.")

    last_cleanup = 0.0
    logger.info("Local MySQL worker started (worker_id=%s).", worker_id)

    while not stop.is_set():
        now = time.monotonic()
        if now - last_cleanup > settings.cleanup_interval_minutes * 60:
            try:
                deleted = cleanup_expired_jobs(storage)
                if deleted:
                    logger.info("Cleaned up %d expired job(s).", deleted)
            except Exception:
                logger.exception("Expired job cleanup failed.")
            last_cleanup = now

        job = None
        try:
            db = SessionLocal()
            try:
                job = JobRepository.claim_next_job(db, worker_id=worker_id)
            finally:
                db.close()
        except Exception:
            logger.exception("Failed polling MySQL for queued jobs.")
            stop.wait(settings.worker_poll_seconds)
            continue

        if job is None:
            stop.wait(settings.worker_poll_seconds)
            continue

        logger.info("Claimed job %s (%s). Launching isolated subprocess.", job.id, job.original_filename)
        result = subprocess.run(
            [sys.executable, "-m", "app.worker.processor", "--job-id", job.id],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            logger.error(
                "Subprocess for job %s failed (exit=%s): %s",
                job.id,
                result.returncode,
                result.stderr.strip(),
            )
            _ensure_failed_on_crash(job.id, result.returncode, result.stderr)
        else:
            logger.info("Subprocess for job %s finished cleanly.", job.id)


if __name__ == "__main__":
    run_worker_loop()
