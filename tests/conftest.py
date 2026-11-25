"""Tests run against a separate Postgres database (TEST_DATABASE_URL), recreated per session."""
import os

import psycopg
import pytest

os.environ.setdefault("EMBED_BACKEND", "fake")  # no model download in tests
os.environ["EMBED_BACKEND"] = "fake"

TEST_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://jobmatch:jobmatch@localhost:55433/jobmatch_test")


def _recreate_db(url: str) -> None:
    base, name = url.rsplit("/", 1)
    with psycopg.connect(f"{base}/postgres", autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        c.execute(f'CREATE DATABASE "{name}"')


@pytest.fixture(scope="session")
def db_url() -> str:
    from app.config import get_settings
    from app.migrate import migrate

    _recreate_db(TEST_URL)
    os.environ["DATABASE_URL"] = TEST_URL
    get_settings.cache_clear()
    migrate(TEST_URL)
    return TEST_URL


@pytest.fixture
def clean_db(db_url: str) -> str:
    with psycopg.connect(db_url) as c:
        c.execute("TRUNCATE jobs, ingest_runs, sources, users, events, eval_runs RESTART IDENTITY CASCADE")
    return db_url
