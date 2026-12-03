from contextlib import asynccontextmanager
import logging
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.health import router as health_router
from app.api.routes.pdf import router as pdf_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.models import Base
from app.db.session import engine
from app.worker.main import run_worker_loop

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    settings.storage_dir.mkdir(parents=True, exist_ok=True)

    if settings.auto_create_tables:
        try:
            Base.metadata.create_all(bind=engine)
            logger.info("Verified database schema tables.")
        except Exception:
            logger.exception("Auto-create tables failed on startup; check DB credentials/SSL.")

    stop_event: threading.Event | None = None
    worker_thread: threading.Thread | None = None
    if settings.embedded_worker:
        stop_event = threading.Event()
        worker_thread = threading.Thread(
            target=run_worker_loop,
            kwargs={"stop_event": stop_event, "install_signals": False},
            name="embedded-pdf-worker",
            daemon=True,
        )
        worker_thread.start()
        logger.info("Embedded PDF worker thread started inside API process.")

    try:
        yield
    finally:
        if stop_event is not None:
            stop_event.set()
        if worker_thread is not None:
            worker_thread.join(timeout=5.0)


def create_app() -> FastAPI:
    app = FastAPI(
        title="TrustMyPDF - Legacy Kannada to Unicode PDF Converter",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health_router)
    app.include_router(pdf_router)
    return app


app = create_app()
