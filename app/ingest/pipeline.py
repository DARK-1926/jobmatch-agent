"""Incremental ingestion: upsert by (source, external_id), hash to detect change,
re-embed only changed rows, deactivate postings missing from the latest fetch."""
import hashlib
import json
from collections.abc import Callable

import psycopg

from app.config import get_settings
from app.db import connect
from app.embed import embed
from app.ingest.clean import normalize_ws
from app.ingest.sources import FETCHERS, SOURCE_INFO, JobRecord


def content_hash(r: JobRecord) -> str:
    payload = json.dumps([r.title, r.company, r.location, r.remote, sorted(r.tags),
                          normalize_ws(r.description_clean), r.salary_min, r.salary_max])
    return hashlib.sha256(payload.encode()).hexdigest()


def embed_text(title: str, company: str, location: str, tags: list[str], desc: str) -> str:
    # Title and tags first: they carry the most signal; description truncated for speed.
    return f"{title}. {company}. {location}. {', '.join(tags)}. {desc[:2000]}"


def ensure_source(conn: psycopg.Connection, name: str) -> int:
    base, attribution = SOURCE_INFO[name]
    row = conn.execute(
        """INSERT INTO sources (name, base_url, attribution) VALUES (%s, %s, %s)
           ON CONFLICT (name) DO UPDATE SET base_url = EXCLUDED.base_url
           RETURNING id""", (name, base, attribution)).fetchone()
    return int(row["id"])  # type: ignore[index]


UPSERT_SQL = """
INSERT INTO jobs (source_id, external_id, title, company, location, remote, seniority,
                  salary_min, salary_max, tags, url, description_raw, description_clean,
                  posted_at, content_hash)
VALUES (%(source_id)s, %(external_id)s, %(title)s, %(company)s, %(location)s, %(remote)s,
        %(seniority)s, %(salary_min)s, %(salary_max)s, %(tags)s, %(url)s, %(description_raw)s,
        %(description_clean)s, %(posted_at)s, %(content_hash)s)
ON CONFLICT (source_id, external_id) DO UPDATE SET
    title = EXCLUDED.title, company = EXCLUDED.company, location = EXCLUDED.location,
    remote = EXCLUDED.remote, seniority = EXCLUDED.seniority, salary_min = EXCLUDED.salary_min,
    salary_max = EXCLUDED.salary_max, tags = EXCLUDED.tags, url = EXCLUDED.url,
    description_raw = EXCLUDED.description_raw, description_clean = EXCLUDED.description_clean,
    posted_at = EXCLUDED.posted_at, content_hash = EXCLUDED.content_hash,
    is_active = TRUE, last_seen_at = now(), updated_at = now()
"""

TOUCH_SQL = """UPDATE jobs SET last_seen_at = now(), is_active = TRUE,
                   updated_at = CASE WHEN is_active THEN updated_at ELSE now() END  -- reactivation is a change
               WHERE source_id = %s AND external_id = %s"""


def ingest_source(name: str, fetch: Callable[[], list[JobRecord]] | None = None,
                  db_url: str | None = None) -> dict[str, int]:
    fetch = fetch or FETCHERS[name]
    with connect(db_url) as conn:
        source_id = ensure_source(conn, name)
        run_id = conn.execute("INSERT INTO ingest_runs (source_id) VALUES (%s) RETURNING id",
                              (source_id,)).fetchone()["id"]  # type: ignore[index]
        conn.commit()
        try:
            counts = _ingest(conn, source_id, fetch())
            conn.execute(
                """UPDATE ingest_runs SET finished_at = now(), status = 'ok', fetched = %(fetched)s,
                   inserted = %(inserted)s, updated = %(updated)s, unchanged = %(unchanged)s,
                   deactivated = %(deactivated)s, embedded = %(embedded)s WHERE id = %(id)s""",
                {**counts, "id": run_id})
            return counts
        except Exception as e:
            conn.rollback()
            conn.execute("UPDATE ingest_runs SET finished_at = now(), status = 'failed', error = %s WHERE id = %s",
                         (str(e)[:500], run_id))
            conn.commit()
            raise


def _ingest(conn: psycopg.Connection, source_id: int, records: list[JobRecord]) -> dict[str, int]:
    # De-duplicate within one fetch (APIs sometimes repeat a posting across pages).
    by_id = {r.external_id: r for r in records}
    existing = {row["external_id"]: row["content_hash"] for row in conn.execute(
        "SELECT external_id, content_hash FROM jobs WHERE source_id = %s", (source_id,))}
    counts = {"fetched": len(by_id), "inserted": 0, "updated": 0, "unchanged": 0,
              "deactivated": 0, "embedded": 0}

    for ext_id, r in by_id.items():
        h = content_hash(r)
        if existing.get(ext_id) == h:
            conn.execute(TOUCH_SQL, (source_id, ext_id))
            counts["unchanged"] += 1
            continue
        counts["updated" if ext_id in existing else "inserted"] += 1
        conn.execute(UPSERT_SQL, {**r.__dict__, "source_id": source_id,
                                  "description_clean": r.description_clean, "content_hash": h})

    # Only deactivate when the fetch returned something; an empty fetch is more likely an outage.
    if by_id:
        cur = conn.execute(
            """UPDATE jobs SET is_active = FALSE, updated_at = now()
               WHERE source_id = %s AND is_active AND NOT (external_id = ANY(%s))""",
            (source_id, list(by_id)))
        counts["deactivated"] = cur.rowcount

    counts["embedded"] = embed_pending(conn, source_id)
    return counts


def embed_pending(conn: psycopg.Connection, source_id: int | None = None, batch: int = 64) -> int:
    """Embed active rows whose embedding is missing or was made from an older hash."""
    rows = conn.execute(
        """SELECT id, title, company, location, tags, description_clean, content_hash FROM jobs
           WHERE is_active AND embedded_hash IS DISTINCT FROM content_hash
             AND (%(sid)s::int IS NULL OR source_id = %(sid)s)""", {"sid": source_id}).fetchall()
    for i in range(0, len(rows), batch):
        chunk = rows[i:i + batch]
        vecs = embed([embed_text(r["title"], r["company"], r["location"], r["tags"], r["description_clean"])
                      for r in chunk])
        for r, v in zip(chunk, vecs, strict=True):
            conn.execute("UPDATE jobs SET embedding = %s, embedded_hash = %s WHERE id = %s",
                         (v, r["content_hash"], r["id"]))
    return len(rows)


def ingest_all() -> dict[str, dict[str, int]]:
    results: dict[str, dict[str, int]] = {}
    for name in get_settings().sources.split(","):
        name = name.strip()
        try:
            results[name] = ingest_source(name)
        except Exception as e:  # one broken source must not stop the others
            results[name] = {"error": 1}
            print(f"[ingest] {name} failed: {e}")
    return results


if __name__ == "__main__":
    print(json.dumps(ingest_all(), indent=2))
