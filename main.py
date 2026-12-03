"""Root ASGI entrypoint alias so both `main:app` and `app.main:app` work."""

from app.main import app

__all__ = ["app"]
