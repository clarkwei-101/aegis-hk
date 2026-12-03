"""FastAPI dependencies for the database layer."""

from __future__ import annotations

from typing import Generator

from sqlalchemy.orm import Session as OrmSession

from app.db.database import get_db as _get_db


def get_db() -> Generator[OrmSession, None, None]:
    """Yield a scoped ORM session (re-exported for ``Depends(get_db)``)."""
    yield from _get_db()
