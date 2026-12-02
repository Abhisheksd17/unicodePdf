import logging
import os
import signal
import socket
import subprocess
import sys
import time

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.repository import JobRepository
from app.db.session import SessionLocal
from app.services.storage_service import LocalStorageService

logger = logging.getLogger(__name__)
_shutdown_requested = False


def _handle_signal(signum, _frame) -> None:
    global _shutdown_requested
    logger.info("Received signal %s; shutting down after current job.", signum)
    _shutdown_requested = True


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


def run_worker_loop() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    storage = LocalStorageService(settings.storage_dir)
    worker_id = f"{socket.gethostname()}-{os.getpid()}"

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    db = SessionLocal()
    try:
        recovered = JobRepository.recover_stale_jobs(
            db, max_attempts=settings.worker_max_attempts
        )
        if recovered:
            logger.info("Recovered %d stale job(s) on startup.", recovered)
    finally:
        db.close()

    last_cleanup = 0.0
    logger.info("Local MySQL worker started (worker_id=%s).", worker_id)

    while not _shutdown_requested:
        now = time.monotonic()
        if now - last_cleanup > settings.cleanup_interval_minutes * 60:
            deleted = cleanup_expired_jobs(storage)
            if deleted:
                logger.info("Cleaned up %d expired job(s).", deleted)
            last_cleanup = now

        db = SessionLocal()
        try:
            job = JobRepository.claim_next_job(db, worker_id=worker_id)
        finally:
            db.close()

        if job is None:
            time.sleep(settings.worker_poll_seconds)
            continue

        logger.info("Claimed job %s (%s). Launching isolated subprocess.", job.id, job.original_filename)
        result = subprocess.run(
            [sys.executable, "-m", "app.worker.processor", "--job-id", job.id],
            check=False,
        )
        logger.info("Subprocess for job %s exited with code %s.", job.id, result.returncode)


if __name__ == "__main__":
    run_worker_loop()
