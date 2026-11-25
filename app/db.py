"""Tiny psycopg helpers. SQL stays visible in each module, no ORM."""
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from app.config import get_settings

# Connections return rows as dicts (dict_row), so type them that way.
Conn = psycopg.Connection[dict[str, Any]]


@contextmanager
def connect(url: str | None = None) -> Iterator[Conn]:
    conn = psycopg.connect(url or get_settings().database_url, row_factory=dict_row)
    try:
        register_vector(conn)
    except psycopg.ProgrammingError:
        pass  # extension not created yet (first migration)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
