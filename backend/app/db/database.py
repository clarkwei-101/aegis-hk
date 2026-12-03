"""Engine / session / initialisation for the Aegis HK SQLite database."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session as OrmSession, sessionmaker

from app.db.models import Base

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = BACKEND_DIR / "data" / "aegis.db"
DEFAULT_DB_URL = f"sqlite:///{DEFAULT_DB_PATH}"

GENESIS_HASH = "0" * 64


def get_db_url() -> str:
    """Resolve the database URL, honouring ``AEGIS_DB_URL``."""
    return os.environ.get("AEGIS_DB_URL") or DEFAULT_DB_URL


def _ensure_parent_dir(url: str) -> None:
    """Create the parent directory for a file-backed SQLite URL."""
    if not url.startswith("sqlite:///"):
        return
    raw = url[len("sqlite:///") :]
    if not raw or raw == ":memory:":
        return
    path = Path(raw)
    path.parent.mkdir(parents=True, exist_ok=True)


_db_url = get_db_url()
_ensure_parent_dir(_db_url)

engine: Engine = create_engine(
    _db_url,
    connect_args={"check_same_thread": False} if _db_url.startswith("sqlite") else {},
    future=True,
)

#: Guards the one-off schema creation so no request pays for it twice.
_initialised = False


@event.listens_for(engine, "connect")
def _set_sqlite_pragmas(dbapi_connection: object, _connection_record: object) -> None:
    """Enable foreign keys and WAL mode on every SQLite connection."""
    if not _db_url.startswith("sqlite"):
        return
    cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
    finally:
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def init_db() -> None:
    """Create every table declared on :class:`app.db.models.Base`.

    Also brings an existing database up to date: ``create_all`` will not add a
    column to a table that already exists, so a database created by an earlier
    build would be missing the newer columns and every INSERT naming one would
    fail with "no such column".
    """
    global _initialised
    Base.metadata.create_all(bind=engine)
    _migrate_columns()
    _initialised = True


#: Columns added after the first release, applied to existing databases.
#: ``table -> {column: SQL type + default}``.
SCHEMA_ADDITIONS: dict[str, dict[str, str]] = {
    "iocs": {
        "source": "TEXT NOT NULL DEFAULT 'bot_capture'",
        "observed_at": "TEXT",
        "query_time": "TEXT",
        "data_scope": "TEXT NOT NULL DEFAULT 'decoy_conversation'",
    },
}


def _migrate_columns() -> None:
    """Add any declared-but-missing columns to the existing tables."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table, columns in SCHEMA_ADDITIONS.items():
            if table not in existing_tables:
                continue
            present = {col["name"] for col in inspector.get_columns(table)}
            for column, ddl in columns.items():
                if column in present:
                    continue
                conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def ensure_db() -> None:
    """Create the schema once, lazily, the first time the API is used."""
    if _initialised:
        return
    init_db()


def reset_db() -> None:
    """Drop and recreate all tables — used by ``POST /api/demo/seed``."""
    global _initialised
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    _initialised = True


def get_db() -> Generator[OrmSession, None, None]:
    """FastAPI dependency yielding a scoped ORM session."""
    ensure_db()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
