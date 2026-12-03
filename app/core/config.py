import os
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()


class Settings(BaseModel):
    """Application settings loaded from environment variables or .env."""

    app_env: str = Field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    log_level: str = Field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))

    # Database configuration (defaults to local MySQL on 127.0.0.1:3306)
    database_url_override: str | None = Field(
        default_factory=lambda: os.getenv("DATABASE_URL")
    )
    mysql_host: str = Field(default_factory=lambda: os.getenv("MYSQL_HOST", "127.0.0.1"))
    mysql_port: int = Field(default_factory=lambda: int(os.getenv("MYSQL_PORT", "3306")))
    mysql_user: str = Field(default_factory=lambda: os.getenv("MYSQL_USER", "trustmypdf_user"))
    mysql_password: str = Field(default_factory=lambda: os.getenv("MYSQL_PASSWORD", "change_me"))
    mysql_database: str = Field(default_factory=lambda: os.getenv("MYSQL_DATABASE", "trustmypdf"))
    mysql_driver: str = Field(default_factory=lambda: os.getenv("MYSQL_DRIVER", "mysqlconnector"))
    mysql_ssl_enabled: bool = Field(
        default_factory=lambda: (
            os.getenv("MYSQL_SSL_ENABLED", "").lower() in {"1", "true", "yes", "on"}
            or os.getenv("MYSQL_PORT", "3306") == "4000"
            or "tidbcloud.com" in os.getenv("MYSQL_HOST", "").lower()
            or bool(os.getenv("MYSQL_SSL_CA"))
        )
    )
    mysql_ssl_ca: str | None = Field(default_factory=lambda: os.getenv("MYSQL_SSL_CA") or None)
    db_pool_size: int = Field(default_factory=lambda: int(os.getenv("DB_POOL_SIZE", "5")))
    db_max_overflow: int = Field(default_factory=lambda: int(os.getenv("DB_MAX_OVERFLOW", "5")))
    db_pool_recycle: int = Field(default_factory=lambda: int(os.getenv("DB_POOL_RECYCLE", "300")))
    auto_create_tables: bool = Field(
        default_factory=lambda: os.getenv("AUTO_CREATE_TABLES", "true").lower()
        in {"1", "true", "yes", "on"}
    )

    # Storage & upload validation
    storage_dir: Path = Field(
        default_factory=lambda: Path(os.getenv("STORAGE_DIR", "./storage/jobs")).resolve()
    )
    max_upload_mb: int = Field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "100")))
    job_ttl_hours: int = Field(default_factory=lambda: int(os.getenv("JOB_TTL_HOURS", "24")))
    cleanup_interval_minutes: int = Field(
        default_factory=lambda: int(os.getenv("CLEANUP_INTERVAL_MINUTES", "60"))
    )

    # Pipeline & worker behavior
    pdf_batch_pages: int = Field(default_factory=lambda: int(os.getenv("PDF_BATCH_PAGES", "15")))
    low_memory_mode: bool = Field(
        default_factory=lambda: os.getenv("LOW_MEMORY_MODE", "false").lower()
        in {"1", "true", "yes", "on"}
    )
    ocr_enabled: bool = Field(
        default_factory=lambda: os.getenv("OCR_ENABLED", "true").lower()
        in {"1", "true", "yes", "on"}
    )
    ocr_dpi: int = Field(default_factory=lambda: int(os.getenv("OCR_DPI", "300")))
    ocr_max_pages: int = Field(default_factory=lambda: int(os.getenv("OCR_MAX_PAGES", "0")))
    ocr_min_char_threshold: int = Field(
        default_factory=lambda: int(os.getenv("OCR_MIN_CHAR_THRESHOLD", "15"))
    )
    worker_poll_seconds: float = Field(
        default_factory=lambda: float(os.getenv("WORKER_POLL_SECONDS", "1.0"))
    )
    worker_max_attempts: int = Field(
        default_factory=lambda: int(os.getenv("WORKER_MAX_ATTEMPTS", "3"))
    )
    embedded_worker: bool = Field(
        default_factory=lambda: os.getenv("EMBEDDED_WORKER", "true").lower()
        in {"1", "true", "yes", "on"}
    )

    @property
    def database_url(self) -> str:
        """Return SQLAlchemy connection URI with utf8mb4 enabled for MySQL."""
        if self.database_url_override:
            return self.database_url_override
        user = quote_plus(self.mysql_user)
        password = quote_plus(self.mysql_password)
        return (
            f"mysql+{self.mysql_driver}://{user}:{password}"
            f"@{self.mysql_host}:{self.mysql_port}/{self.mysql_database}"
            "?charset=utf8mb4"
        )

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
