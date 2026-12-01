"""SQLAlchemy engine and session setup.

Uses SQLite for the local POC. Swap DATABASE_URL to a PostgreSQL DSN
(e.g. postgresql+psycopg2://...) and install its driver. The schema is managed
by Alembic migrations under backend/migrations/.
"""

from collections.abc import Generator
from pathlib import Path
from typing import Optional

from sqlalchemy import Engine, create_engine, event, inspect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def _build_engine_kwargs() -> dict:
    kwargs: dict = {"echo": settings.debug}
    if settings.is_sqlite:
        # Required for SQLite + FastAPI (multi-threaded request handling)
        kwargs["connect_args"] = {"check_same_thread": False}
    return kwargs


engine = create_engine(settings.database_url, **_build_engine_kwargs())


if settings.is_sqlite:

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a DB session and closes it afterward."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


_BACKEND_DIR = Path(__file__).resolve().parents[2]
BASELINE_REVISION = "0001"


def _alembic_config():
    from alembic.config import Config

    config = Config(str(_BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))
    return config


def init_db(bind: Optional[Engine] = None) -> None:
    """Bring the schema up to the latest migration. Safe to call on every startup.

    Databases created before migrations existed (by `create_all`) have the
    baseline tables but no `alembic_version` table. They are stamped at the
    baseline revision first, so their data is kept and only newer migrations run.
    """
    from alembic import command

    config = _alembic_config()
    with (bind or engine).begin() as connection:
        tables = set(inspect(connection).get_table_names())
        config.attributes["connection"] = connection
        if tables and "alembic_version" not in tables:
            logger.info("Existing database without migration history; stamping baseline")
            command.stamp(config, BASELINE_REVISION)
        command.upgrade(config, "head")
    logger.info(
        "Database migrated to head (%s)", "sqlite" if settings.is_sqlite else "other"
    )
