"""Three retrieval modes over active jobs: dense (pgvector HNSW), keyword (FTS), hybrid (RRF)."""
from dataclasses import dataclass, field
from typing import Any

import psycopg

from app.config import get_settings
from app.embed import embed
from app.retrieval.rrf import rrf

MODES = ("dense", "keyword", "hybrid")


@dataclass
class Filters:
    remote: bool | None = None
    location: str | None = None      # case-insensitive substring
    seniority: str | None = None
    source: str | None = None
    exclude_companies: list[str] = field(default_factory=list)


def _where(f: Filters) -> tuple[str, dict[str, Any]]:
    """Build the shared WHERE clause. Parameters are always bound, never formatted in."""
    parts = ["j.is_active"]
    params: dict[str, Any] = {}
    if f.remote is not None:
        parts.append("j.remote = %(remote)s")
        params["remote"] = f.remote
    if f.location:
        parts.append("j.location ILIKE %(location)s")
        params["location"] = f"%{f.location}%"
    if f.seniority:
        parts.append("j.seniority = %(seniority)s")
        params["seniority"] = f.seniority
    if f.source:
        parts.append("j.source_id = (SELECT id FROM sources WHERE name = %(source)s)")
        params["source"] = f.source
    if f.exclude_companies:
        parts.append("NOT (lower(j.company) = ANY(%(excl)s))")
        params["excl"] = [c.lower() for c in f.exclude_companies]
    return " AND ".join(parts), params


DENSE_SQL = """
SELECT j.id, 1 - (j.embedding <=> %(qvec)s) AS score
FROM jobs j
WHERE {where} AND j.embedding IS NOT NULL
ORDER BY j.embedding <=> %(qvec)s
LIMIT %(k)s
"""

KEYWORD_SQL = """
SELECT j.id, ts_rank_cd(j.tsv, q) AS score
FROM jobs j, websearch_to_tsquery('english', %(q)s) q
WHERE {where} AND j.tsv @@ q
ORDER BY score DESC, j.id
LIMIT %(k)s
"""

# Fallback when websearch AND-matching finds nothing (e.g. typos or long vague queries):
# OR the terms together so partial matches still rank.
KEYWORD_OR_SQL = """
SELECT j.id, ts_rank_cd(j.tsv, q) AS score
FROM jobs j, to_tsquery('english', %(qor)s) q
WHERE {where} AND j.tsv @@ q
ORDER BY score DESC, j.id
LIMIT %(k)s
"""


def dense(conn: psycopg.Connection, query: str, f: Filters, k: int, ef_search: int | None = None) -> list[int]:
    where, params = _where(f)
    ef = ef_search or get_settings().hnsw_ef_search
    # SET LOCAL only lasts for this transaction; value is an int we control, not user input.
    conn.execute(f"SET LOCAL hnsw.ef_search = {int(ef)}")
    qvec = embed([query], is_query=True)[0]
    rows = conn.execute(DENSE_SQL.format(where=where), {**params, "qvec": qvec, "k": k}).fetchall()
    return [r["id"] for r in rows]


def _or_query(query: str) -> str:
    words = ["".join(ch for ch in w if ch.isalnum()) for w in query.split()]
    return " | ".join(w for w in words if w)


def keyword(conn: psycopg.Connection, query: str, f: Filters, k: int) -> list[int]:
    where, params = _where(f)
    rows = conn.execute(KEYWORD_SQL.format(where=where), {**params, "q": query, "k": k}).fetchall()
    if not rows and _or_query(query):
        rows = conn.execute(KEYWORD_OR_SQL.format(where=where), {**params, "qor": _or_query(query), "k": k}).fetchall()
    return [r["id"] for r in rows]


def search(conn: psycopg.Connection, query: str, filters: Filters | None = None, k: int = 10,
           mode: str | None = None, rrf_k: int | None = None, ef_search: int | None = None) -> list[int]:
    s = get_settings()
    f = filters or Filters()
    mode = mode or s.search_mode
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    if mode == "dense":
        return dense(conn, query, f, k, ef_search)
    if mode == "keyword":
        return keyword(conn, query, f, k)
    pool = max(k, s.candidate_k)
    fused = rrf([dense(conn, query, f, pool, ef_search), keyword(conn, query, f, pool)], k=rrf_k or s.rrf_k)
    return [doc_id for doc_id, _ in fused[:k]]


def get_jobs(conn: psycopg.Connection, ids: list[int]) -> list[dict[str, Any]]:
    """Fetch jobs keeping the order of ids."""
    if not ids:
        return []
    rows = conn.execute(
        """SELECT j.id, j.title, j.company, j.location, j.remote, j.seniority, j.salary_min, j.salary_max,
                  j.tags, j.url, j.description_clean, j.posted_at, s.name AS source, s.attribution
           FROM jobs j JOIN sources s ON s.id = j.source_id WHERE j.id = ANY(%s)""", (ids,)).fetchall()
    by_id = {r["id"]: r for r in rows}
    return [by_id[i] for i in ids if i in by_id]
