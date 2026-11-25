"""HTTP API: chat, search, feedback, admin refresh/stats, health/readiness, static UI."""
import json
import logging
import pathlib
import time
import uuid
from collections import defaultdict, deque
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from app.agent.loop import run_agent
from app.agent.tools import record_feedback, search_and_rank
from app.config import get_settings
from app.db import connect
from app.llm import make_client


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        base = {"ts": round(record.created, 3), "level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        for k in ("request_id", "path", "status", "latency_ms", "tool", "error"):
            if hasattr(record, k):
                base[k] = getattr(record, k)
        return json.dumps(base)


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
log = logging.getLogger("api")

app = FastAPI(title="JobMatch Agent")
STATIC = pathlib.Path(__file__).resolve().parent.parent / "static"

# In-memory sliding window per session. Fine for one process; Redis would be needed for many.
_hits: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(session_id: str) -> None:
    now, window = time.time(), _hits[session_id]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= get_settings().rate_limit_per_min:
        raise HTTPException(429, "Too many requests for this session, wait a minute.")
    window.append(now)


@app.middleware("http")
async def request_id_mw(request: Request, call_next: Any) -> Any:
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    request.state.request_id = rid
    t = time.perf_counter()
    response = await call_next(request)
    response.headers["x-request-id"] = rid
    log.info("request", extra={"request_id": rid, "path": request.url.path, "status": response.status_code,
                               "latency_ms": int((time.perf_counter() - t) * 1000)})
    return response


def require_admin(x_admin_token: str = Header(default="")) -> None:
    if x_admin_token != get_settings().admin_token or x_admin_token in ("", "change-me"):
        raise HTTPException(401, "admin token required")


class ChatIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)
    message: str = Field(min_length=1, max_length=2000)


class SearchIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)
    query: str = Field(min_length=1, max_length=500)
    filters: dict[str, Any] = Field(default_factory=dict)
    k: int = Field(default=10, ge=1, le=50)
    mode: str | None = None


class FeedbackIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)
    job_id: int
    vote: int = Field(description="1 or -1")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}  # process is alive


@app.get("/ready")
def ready() -> JSONResponse:
    try:  # ready = database reachable and has active jobs
        with connect() as conn:
            n = conn.execute("SELECT count(*) AS n FROM jobs WHERE is_active").fetchone()["n"]  # type: ignore[index]
        return JSONResponse({"status": "ready", "active_jobs": n})
    except Exception as e:
        return JSONResponse({"status": "not_ready", "error": type(e).__name__}, status_code=503)


@app.post("/chat")
def chat(body: ChatIn, request: Request) -> dict[str, Any]:
    rate_limit(body.session_id)
    with connect() as conn:
        return run_agent(conn, make_client(), body.session_id, body.message, request.state.request_id)


@app.post("/search")
def search_endpoint(body: SearchIn) -> dict[str, Any]:
    rate_limit(body.session_id)
    try:
        with connect() as conn:
            from app.agent.memory import ensure_user

            ensure_user(conn, body.session_id)
            jobs = search_and_rank(conn, body.session_id, body.query, body.filters, body.k, body.mode)
            conn.execute("INSERT INTO events (user_id, kind) VALUES (%s, 'search')", (body.session_id,))
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e)) from e
    return {"results": [{k: j[k] for k in ("id", "title", "company", "location", "remote", "url", "source",
                                           "rank_score", "contributions")} for j in jobs]}


@app.post("/feedback")
def feedback(body: FeedbackIn) -> dict[str, Any]:
    rate_limit(body.session_id)
    try:
        with connect() as conn:
            return record_feedback(conn, body.session_id, body.job_id, body.vote)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/admin/refresh", dependencies=[Depends(require_admin)])
def admin_refresh() -> dict[str, Any]:
    from app.ingest.pipeline import ingest_all

    return ingest_all()


@app.get("/admin/stats", dependencies=[Depends(require_admin)])
def admin_stats() -> dict[str, Any]:
    """Real counts straight from the tables; nothing estimated."""
    with connect() as conn:
        q = lambda sql: conn.execute(sql).fetchone()  # noqa: E731
        jobs = q("SELECT count(*) FILTER (WHERE is_active) AS active, count(*) AS total FROM jobs")
        users = q("SELECT count(*) AS n FROM users")
        ev = conn.execute("SELECT kind, count(*) AS n FROM events GROUP BY kind ORDER BY kind").fetchall()
        chat = q("""SELECT count(*) AS chats,
                    coalesce(sum((data->>'quotes')::int), 0) AS quotes,
                    coalesce(sum((data->>'grounded')::int), 0) AS grounded,
                    coalesce(sum((data->>'match_retries')::int), 0) AS retries,
                    count(*) FILTER (WHERE (data->>'match_failed')::boolean) AS failed,
                    percentile_cont(0.5) WITHIN GROUP (ORDER BY (data->>'latency_ms')::int) AS p50_ms,
                    percentile_cont(0.95) WITHIN GROUP (ORDER BY (data->>'latency_ms')::int) AS p95_ms
                    FROM events WHERE kind = 'chat'""")
        fb = q("SELECT count(*) FILTER (WHERE vote = 1) AS up, count(*) FILTER (WHERE vote = -1) AS down FROM feedback")
        runs = conn.execute("""SELECT s.name, r.status, r.started_at, r.fetched, r.inserted, r.updated, r.unchanged,
                                      r.deactivated, r.embedded FROM ingest_runs r JOIN sources s ON s.id = r.source_id
                               ORDER BY r.id DESC LIMIT 5""").fetchall()
    return {"jobs": jobs, "users": users["n"], "events": {r["kind"]: r["n"] for r in ev}, "chat": chat,  # type: ignore[index]
            "feedback": fb, "recent_ingest_runs": runs}
