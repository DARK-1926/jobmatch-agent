"""Print EXPLAIN ANALYZE for the three key queries (pasted into docs/DESIGN.md)."""
import re

from app.db import connect
from app.embed import embed
from app.retrieval.search import DENSE_SQL, KEYWORD_SQL, Filters, _where

CHANGED_SQL = """
SELECT j.id, j.title FROM jobs j
WHERE j.is_active AND j.updated_at > (
    SELECT coalesce(max(started_at), '-infinity') FROM ingest_runs WHERE status = 'ok'
      AND id < (SELECT max(id) FROM ingest_runs))
ORDER BY j.updated_at DESC LIMIT 50
"""


def show(conn, title: str, sql: str, params: dict) -> None:  # type: ignore[no-untyped-def, type-arg]
    print(f"\n### {title}\n```")
    for row in conn.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql, params).fetchall():
        print(re.sub(r"'\[[^\]]{40,}\]'", "'[...384 floats...]'", row["QUERY PLAN"]))
    print("```")


if __name__ == "__main__":
    with connect() as conn:
        conn.execute("SET LOCAL hnsw.ef_search = 40")
        n = conn.execute("SELECT count(*) AS n FROM jobs").fetchone()["n"]  # type: ignore[index]
        print(f"rows in jobs: {n}")
        where, p = _where(Filters(remote=True))
        q = embed(["python backend developer"], is_query=True)[0]
        show(conn, "Dense with filter (remote = true), k=10", DENSE_SQL.format(where=where), {**p, "qvec": q, "k": 10})
        where, p = _where(Filters())
        show(conn, "Dense, no filter, k=10 (HNSW)", DENSE_SQL.format(where=where), {**p, "qvec": q, "k": 10})
        # At ~1k rows the planner prefers an exact seq scan. Force the index once to show the HNSW plan.
        conn.execute("SET LOCAL enable_seqscan = off")
        conn.execute("SET LOCAL enable_bitmapscan = off")
        show(conn, "Dense, no filter, seqscan disabled (forces HNSW)", DENSE_SQL.format(where=where),
             {**p, "qvec": q, "k": 10})
        conn.execute("SET LOCAL enable_seqscan = on")
        conn.execute("SET LOCAL enable_bitmapscan = on")
        show(conn, "Keyword: 'python backend'", KEYWORD_SQL.format(where=where), {**p, "q": "python backend", "k": 10})
        show(conn, "Active jobs changed since last run", CHANGED_SQL, {})
