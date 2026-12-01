"""Migrations stay in step with the ORM models and upgrade legacy databases."""

from __future__ import annotations

from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

import app.models  # noqa: F401
from app.database.session import Base, engine, init_db


def test_migrations_match_models() -> None:
    """Fails when a model changes without a matching migration.

    Fix: `cd backend && alembic revision --autogenerate -m "<change>"`.
    """
    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection, opts={"compare_type": True}
        )
        diff = compare_metadata(context, Base.metadata)
    assert diff == [], f"Models and migrations differ: {diff}"


def test_legacy_create_all_database_is_stamped_and_keeps_data(tmp_path: Path) -> None:
    legacy = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    Base.metadata.create_all(legacy)
    with legacy.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO qa_execution_runs (run_id, story_id, status, trigger_source,"
                " total_test_cases, passed_count, failed_count, blocked_count,"
                " not_run_count) VALUES ('RUN-1', 'S-1', 'queued', 'manual', 0, 0, 0, 0, 0)"
            )
        )

    init_db(legacy)

    with legacy.connect() as conn:
        assert "alembic_version" in inspect(conn).get_table_names()
        assert conn.execute(text("SELECT count(*) FROM qa_execution_runs")).scalar() == 1
    legacy.dispose()


def test_init_db_is_idempotent(tmp_path: Path) -> None:
    fresh = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    init_db(fresh)
    init_db(fresh)
    with fresh.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version is not None
    fresh.dispose()
