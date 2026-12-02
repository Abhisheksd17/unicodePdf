-- Manual MySQL 8.0+ bootstrap script (equivalent to Alembic migration 0001).
CREATE DATABASE IF NOT EXISTS trustmypdf
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE trustmypdf;

CREATE TABLE IF NOT EXISTS jobs (
    id VARCHAR(36) PRIMARY KEY,
    original_filename VARCHAR(512) NOT NULL,
    file_size_bytes BIGINT NOT NULL,
    total_pages INT NULL,
    processed_pages INT NOT NULL DEFAULT 0,
    output_mode VARCHAR(32) NOT NULL DEFAULT 'reflowed',
    status VARCHAR(32) NOT NULL DEFAULT 'QUEUED',
    worker_id VARCHAR(128) NULL,
    detected_fonts JSON NULL,
    ocr_pages_count INT NOT NULL DEFAULT 0,
    unmapped_chars_count INT NOT NULL DEFAULT 0,
    input_path VARCHAR(1024) NOT NULL,
    output_path VARCHAR(1024) NULL,
    error_message TEXT NULL,
    attempts INT NOT NULL DEFAULT 0,
    created_at DATETIME(6) NOT NULL,
    started_at DATETIME(6) NULL,
    completed_at DATETIME(6) NULL,
    expires_at DATETIME(6) NOT NULL,
    INDEX idx_jobs_status_created (status, created_at),
    INDEX idx_jobs_expires_at (expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS job_pages (
    job_id VARCHAR(36) NOT NULL,
    page_number INT NOT NULL,
    route VARCHAR(32) NOT NULL,
    fonts_used JSON NULL,
    ocr_confidence DECIMAL(5,2) NULL,
    unmapped_count INT NOT NULL DEFAULT 0,
    processing_ms INT NULL,
    PRIMARY KEY (job_id, page_number),
    CONSTRAINT fk_job_pages_job
        FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS unmapped_glyph_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    job_id VARCHAR(36) NOT NULL,
    page_number INT NOT NULL,
    font_name VARCHAR(255) NOT NULL,
    raw_sequence VARCHAR(128) NOT NULL,
    context_snippet VARCHAR(512) NULL,
    occurrences INT NOT NULL DEFAULT 1,
    INDEX idx_unmapped_font_seq (font_name, raw_sequence),
    CONSTRAINT fk_unmapped_job
        FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
