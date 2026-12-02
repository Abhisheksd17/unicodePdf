from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class JobStatus(StrEnum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class OutputMode(StrEnum):
    REFLOWED = "reflowed"
    LAYOUT_PRESERVING = "layout_preserving"


class PageRoute(StrEnum):
    LEGACY_MAP = "LEGACY_MAP"
    UNICODE_PASSTHROUGH = "UNICODE_PASSTHROUGH"
    OCR = "OCR"
    MIXED = "MIXED"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Job(Base):
    """Represents a single PDF conversion job persisted in MySQL."""

    __tablename__ = "jobs"
    __table_args__ = (
        Index("idx_jobs_status_created", "status", "created_at"),
        Index("idx_jobs_expires_at", "expires_at"),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_unicode_ci",
        },
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_pages: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processed_pages: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_mode: Mapped[str] = mapped_column(
        SAEnum(OutputMode, values_callable=lambda x: [e.value for e in x], native_enum=False),
        nullable=False,
        default=OutputMode.REFLOWED.value,
    )
    status: Mapped[str] = mapped_column(
        SAEnum(JobStatus, values_callable=lambda x: [e.value for e in x], native_enum=False),
        nullable=False,
        default=JobStatus.QUEUED.value,
    )
    worker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    detected_fonts: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ocr_pages_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unmapped_chars_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    input_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    output_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    pages: Mapped[list["JobPage"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    unmapped_logs: Mapped[list["UnmappedGlyphLog"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


class JobPage(Base):
    """Per-page inspection, routing, and conversion telemetry."""

    __tablename__ = "job_pages"
    __table_args__ = (
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_unicode_ci",
        },
    )

    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True
    )
    page_number: Mapped[int] = mapped_column(Integer, primary_key=True)
    route: Mapped[str] = mapped_column(
        SAEnum(PageRoute, values_callable=lambda x: [e.value for e in x], native_enum=False),
        nullable=False,
    )
    fonts_used: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ocr_confidence: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    unmapped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processing_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    job: Mapped["Job"] = relationship(back_populates="pages")


class UnmappedGlyphLog(Base):
    """Diagnostic log of unmapped legacy glyph sequences encountered during conversion."""

    __tablename__ = "unmapped_glyph_logs"
    __table_args__ = (
        Index("idx_unmapped_font_seq", "font_name", "raw_sequence"),
        {
            "mysql_engine": "InnoDB",
            "mysql_charset": "utf8mb4",
            "mysql_collate": "utf8mb4_unicode_ci",
        },
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    font_name: Mapped[str] = mapped_column(String(255), nullable=False)
    raw_sequence: Mapped[str] = mapped_column(String(128), nullable=False)
    context_snippet: Mapped[str | None] = mapped_column(String(512), nullable=True)
    occurrences: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    job: Mapped["Job"] = relationship(back_populates="unmapped_logs")
