"""Database setup and session management using SQLAlchemy with SQLite."""

import json
import subprocess
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},
    echo=settings.debug,
)


@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """Enable WAL mode and foreign keys on SQLite connections."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Base class for all database models."""


def get_db() -> Session:
    """Get a database session.

    Yields a session and ensures it is closed after use.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables."""
    import app.models.user  # noqa: F401
    import app.models.resume  # noqa: F401
    import app.models.job  # noqa: F401
    import app.models.application  # noqa: F401

    Base.metadata.create_all(bind=engine)


def team_db_execute(sql: str) -> list[dict[str, Any]]:
    """Execute a SQL statement via the team-db CLI (shared sync).

    Use this for syncing data across team members via Turso.
    For local-only operations, use the SQLAlchemy session directly.
    """
    result = subprocess.run(
        ["team-db", sql],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"team-db error: {result.stderr}")
    return json.loads(result.stdout)