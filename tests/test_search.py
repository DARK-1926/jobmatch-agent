"""Search modes and filters against a tiny index (fake embeddings, real Postgres FTS)."""
import pytest

from app.db import connect
from app.ingest.pipeline import ingest_source
from app.ingest.sources import JobRecord
from app.retrieval.search import Filters, search


def rec(ext_id: str, title: str, desc: str, location: str = "Berlin", remote: bool = False) -> JobRecord:
    return JobRecord(external_id=ext_id, title=title, company=f"C{ext_id}", location=location, remote=remote,
                     url=f"https://example.org/{ext_id}", description_raw=f"<p>{desc}</p>", tags=[])


@pytest.fixture
def index(clean_db: str) -> str:
    jobs = [
        rec("1", "Python Backend Engineer", "Build APIs with Python, FastAPI and PostgreSQL."),
        rec("2", "React Frontend Developer", "Build UIs with React and TypeScript.", remote=True),
        rec("3", "Data Engineer", "Python pipelines with Airflow and SQL.", location="Munich", remote=True),
        rec("4", "Sales Manager", "Grow accounts in DACH."),
    ]
    ingest_source("arbeitnow", fetch=lambda: jobs, db_url=clean_db)
    return clean_db


@pytest.mark.parametrize("mode", ["dense", "keyword", "hybrid"])
def test_modes_find_python_jobs(index: str, mode: str) -> None:
    with connect(index) as c:
        ids = search(c, "python backend", k=2, mode=mode)
    assert ids and ids[0] == 1


@pytest.mark.parametrize("mode", ["dense", "keyword", "hybrid"])
def test_filters_apply_in_every_mode(index: str, mode: str) -> None:
    with connect(index) as c:
        ids = search(c, "python", Filters(remote=True, location="munich"), k=5, mode=mode)
    assert ids == [3]


def test_keyword_or_fallback_handles_extra_words(index: str) -> None:
    with connect(index) as c:
        assert 2 in search(c, "react pythonx kotlin", k=5, mode="keyword")


def test_inactive_jobs_never_returned(index: str) -> None:
    with connect(index) as c:
        c.execute("UPDATE jobs SET is_active = FALSE WHERE id = 1")
        assert 1 not in search(c, "python backend", k=5, mode="hybrid")


def test_bad_mode_rejected(index: str) -> None:
    with connect(index) as c, pytest.raises(ValueError):
        search(c, "x", mode="magic")
