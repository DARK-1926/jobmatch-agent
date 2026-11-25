"""Ingest must be idempotent: no duplicates, deactivate missing, re-embed only changed rows."""
import psycopg

from app.ingest.clean import html_to_text
from app.ingest.pipeline import ingest_source
from app.ingest.sources import JobRecord


def rec(ext_id: str, title: str, desc: str = "<p>Python and SQL</p>") -> JobRecord:
    return JobRecord(external_id=ext_id, title=title, company="Acme", location="Berlin",
                     remote=False, url=f"https://example.org/{ext_id}", description_raw=desc, tags=["python"])


def count(url: str, sql: str) -> int:
    with psycopg.connect(url) as c:
        return int(c.execute(sql).fetchone()[0])  # type: ignore[index]


def test_second_ingest_is_idempotent(clean_db: str) -> None:
    batch = [rec("a", "Backend Engineer"), rec("b", "Data Engineer"), rec("c", "ML Intern")]
    first = ingest_source("arbeitnow", fetch=lambda: batch, db_url=clean_db)
    assert first == {"fetched": 3, "inserted": 3, "updated": 0, "unchanged": 0, "deactivated": 0, "embedded": 3}

    second = ingest_source("arbeitnow", fetch=lambda: batch, db_url=clean_db)
    assert second == {"fetched": 3, "inserted": 0, "updated": 0, "unchanged": 3, "deactivated": 0, "embedded": 0}
    assert count(clean_db, "SELECT count(*) FROM jobs") == 3


def test_changed_and_removed_postings(clean_db: str) -> None:
    ingest_source("arbeitnow", fetch=lambda: [rec("a", "Backend Engineer"), rec("b", "Data Engineer")],
                  db_url=clean_db)
    # 'a' changes text, 'b' disappears, 'd' is new
    nxt = [rec("a", "Backend Engineer", "<p>Python, Go and SQL</p>"), rec("d", "Frontend Dev")]
    out = ingest_source("arbeitnow", fetch=lambda: nxt, db_url=clean_db)
    assert out["inserted"] == 1 and out["updated"] == 1 and out["deactivated"] == 1
    assert out["embedded"] == 2  # only changed + new rows are re-embedded
    assert count(clean_db, "SELECT count(*) FROM jobs WHERE NOT is_active AND external_id = 'b'") == 1
    assert count(clean_db, "SELECT count(*) FROM ingest_runs WHERE status = 'ok'") == 2


def test_reappearing_posting_is_reactivated(clean_db: str) -> None:
    ingest_source("arbeitnow", fetch=lambda: [rec("a", "X"), rec("b", "Y")], db_url=clean_db)
    ingest_source("arbeitnow", fetch=lambda: [rec("a", "X")], db_url=clean_db)
    ingest_source("arbeitnow", fetch=lambda: [rec("a", "X"), rec("b", "Y")], db_url=clean_db)
    assert count(clean_db, "SELECT count(*) FROM jobs WHERE is_active") == 2


def test_empty_fetch_does_not_deactivate(clean_db: str) -> None:
    ingest_source("arbeitnow", fetch=lambda: [rec("a", "X")], db_url=clean_db)
    out = ingest_source("arbeitnow", fetch=lambda: [], db_url=clean_db)
    assert out["deactivated"] == 0


def test_html_is_stripped_safely() -> None:
    text = html_to_text("<h2>Role</h2><script>alert(1)</script><p>Use &amp; love <b>Python</b></p>")
    assert "alert" not in text and "Use & love Python" in text
