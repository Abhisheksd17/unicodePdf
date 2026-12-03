from collections.abc import Generator
from pathlib import Path

import certifi
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings

_DEBIAN_CA_BUNDLE = Path("/etc/ssl/certs/ca-certificates.crt")


def resolve_ssl_ca_path(settings: Settings) -> str:
    """Resolve CA bundle path for TiDB Cloud Serverless TLS on Render or local OS."""
    if settings.mysql_ssl_ca:
        return settings.mysql_ssl_ca
    if _DEBIAN_CA_BUNDLE.exists():
        return str(_DEBIAN_CA_BUNDLE)
    return certifi.where()


def build_connect_args(url: str, settings: Settings) -> dict:
    """Build driver-specific TLS connect_args when SSL is enabled (e.g., TiDB Cloud port 4000)."""
    if not url.startswith("mysql") or not settings.mysql_ssl_enabled:
        return {}
    ca_path = resolve_ssl_ca_path(settings)
    if "+pymysql" in url:
        return {"ssl": {"ca": ca_path}}
    return {"ssl_ca": ca_path, "ssl_verify_cert": True}


def build_engine(
    database_url: str | None = None,
    settings: Settings | None = None,
) -> Engine:
    """Create a SQLAlchemy engine tuned for TiDB Cloud Serverless / MySQL or test SQLite."""
    cfg = settings or get_settings()
    url = database_url or cfg.database_url
    kwargs: dict = {"pool_pre_ping": True}
    if url.startswith("mysql"):
        kwargs.update(
            {
                "pool_size": cfg.db_pool_size,
                "max_overflow": cfg.db_max_overflow,
                "pool_recycle": cfg.db_pool_recycle,
            }
        )
        connect_args = build_connect_args(url, cfg)
        if connect_args:
            kwargs["connect_args"] = connect_args
    return create_engine(url, **kwargs)


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ping_database(db: Session) -> bool:
    """Verify live database connectivity."""
    db.execute(text("SELECT 1"))
    return True
