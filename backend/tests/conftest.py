"""Test-wide setup: give every pytest run its own throwaway database.

The app builds its settings and SQLAlchemy engine at import time, so
DATABASE_URL must be set here, before any test module imports `app`.

The override is unconditional on purpose. Automated execution launches mapped
pytest scripts with the backend's own environment, which includes the live
DATABASE_URL. Without this override, those runs (and plain `pytest`) would
write test data into the developer's qa_agent.db.

Set TEST_DATABASE_URL to run the suite against a different database.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest

_TMP_DIR = Path(tempfile.mkdtemp(prefix="qa-agent-tests-"))
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", f"sqlite:///{_TMP_DIR / 'test.db'}"
)


@pytest.fixture(scope="session", autouse=True)
def _test_database():
    """Create the schema once per session, then delete the temp database."""
    from app.database.session import engine, init_db

    init_db()
    yield
    engine.dispose()
    shutil.rmtree(_TMP_DIR, ignore_errors=True)
