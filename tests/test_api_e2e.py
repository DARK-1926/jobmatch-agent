"""End-to-end through the HTTP API with the fake LLM and fake embeddings: no network at all."""
import os

import pytest
from fastapi.testclient import TestClient

from app.ingest.pipeline import ingest_source
from app.ingest.sources import JobRecord

SID = "e2e-session-1"


@pytest.fixture
def client(clean_db: str) -> TestClient:
    os.environ["LLM_BACKEND"] = "fake"
    os.environ["ADMIN_TOKEN"] = "test-admin-token"
    from app.config import get_settings

    get_settings.cache_clear()
    jobs = [JobRecord(external_id=str(i), title=t, company=f"Co{i}", location="Berlin", remote=r,
                      url=f"https://example.org/{i}", description_raw=f"<p>{d}</p>")
            for i, (t, d, r) in enumerate([("Python Backend Intern", "Build APIs in Python. Use FastAPI.", True),
                                           ("Python Data Intern", "Python and SQL pipelines. Learn dbt.", True),
                                           ("Java Developer", "Spring Boot in Java. Office in Berlin.", False)])]
    ingest_source("arbeitnow", fetch=lambda: jobs, db_url=clean_db)
    from app import main

    main._hits.clear()
    return TestClient(main.app)


def test_chat_feedback_and_stats(client: TestClient) -> None:
    r = client.post("/chat", json={"session_id": SID, "message": "remote python internship"})
    assert r.status_code == 200 and r.headers["x-request-id"]
    body = r.json()
    assert body["matches"] and all(m["explanation"] for m in body["matches"])
    assert body["grounding"]["grounded"] == body["grounding"]["quotes"] > 0

    second = body["matches"][1]
    assert client.post("/feedback", json={"session_id": SID, "job_id": second["job_id"], "vote": 1}).status_code == 200
    again = client.post("/chat", json={"session_id": SID, "message": "remote python internship"}).json()
    after = next(m for m in again["matches"] if m["job_id"] == second["job_id"])
    # the upvote adds exactly w_feedback (0.07) to that job's score
    assert after["contributions"]["feedback"] == 0.07
    assert after["rank_score"] == pytest.approx(second["rank_score"] + 0.07, abs=1e-3)

    assert client.get("/admin/stats").status_code == 401
    stats = client.get("/admin/stats", headers={"x-admin-token": "test-admin-token"}).json()
    assert stats["events"]["chat"] == 2 and stats["feedback"]["up"] == 1 and stats["jobs"]["active"] == 3


def test_search_modes_and_validation(client: TestClient) -> None:
    for mode in ("dense", "keyword", "hybrid"):
        r = client.post("/search", json={"session_id": SID, "query": "python", "mode": mode, "k": 2})
        assert r.status_code == 200 and len(r.json()["results"]) == 2
    assert client.post("/search", json={"session_id": SID, "query": "x", "mode": "magic"}).status_code == 400
    assert client.post("/feedback", json={"session_id": SID, "job_id": 1, "vote": 5}).status_code == 400


def test_health_ready_and_rate_limit(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json()["active_jobs"] == 3
    codes = [client.post("/search", json={"session_id": "rate-limit-1", "query": "python"}).status_code
             for _ in range(25)]
    assert codes.count(429) == 5  # default limit is 20 per minute per session
