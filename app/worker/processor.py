import argparse
import logging
import sys

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.repository import JobRepository
from app.db.session import SessionLocal
from app.services.conversion_pipeline import ConversionPipeline

logger = logging.getLogger(__name__)


def process_single_job(job_id: str) -> int:
    """Execute one PDF conversion job inside an isolated worker child process."""
    db = SessionLocal()
    try:
        job = JobRepository.get_job(db, job_id)
        if job is None:
            logger.error("Job %s not found in MySQL.", job_id)
            return 1

        pipeline = ConversionPipeline(db=db)
        pipeline.run(job)
        return 0
    except Exception as exc:
        logger.exception("Job %s failed: %s", job_id, exc)
        JobRepository.mark_failed(db, job_id=job_id, error_message=str(exc))
        return 1
    finally:
        db.close()


def main() -> None:
    configure_logging(get_settings().log_level)
    parser = argparse.ArgumentParser(description="Run a single conversion job by ID")
    parser.add_argument("--job-id", required=True)
    args = parser.parse_args()
    sys.exit(process_single_job(args.job_id))


if __name__ == "__main__":
    main()
