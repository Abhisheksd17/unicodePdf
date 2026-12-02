import logging
import sys


def configure_logging(level: str = "INFO") -> None:
    """Configure consistent console logging for both API and worker processes."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        stream=sys.stdout,
        force=True,
    )
