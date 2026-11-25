"""Tools the agent can call. Each takes plain JSON args and returns a JSON-able dict."""
from typing import Any

import psycopg

from app.agent import memory
from app.config import get_settings
from app.db import Conn
from app.ranking import Profile, rank, rank_scaled
from app.retrieval.search import MODES, Filters, get_jobs, search

TOOL_SPECS: list[dict[str, Any]] = [
    {"type": "function", "function": {
        "name": "search_jobs",
        "description": "Search active job postings and rank them for this user (their saved preferences are applied).",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "What to look for, e.g. 'python backend intern'"},
            "filters": {"type": "object", "properties": {
                "remote": {"type": "boolean"}, "location": {"type": "string"},
                "seniority": {"type": "string", "enum": ["intern", "junior", "mid", "senior", "lead"]}}},
            "k": {"type": "integer", "minimum": 1, "maximum": 20},
            "mode": {"type": "string", "enum": list(MODES)}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "get_job", "description": "Get the full text of one job by id.",
        "parameters": {"type": "object", "properties": {"job_id": {"type": "integer"}}, "required": ["job_id"]}}},
    {"type": "function", "function": {
        "name": "save_preference",
        "description": "Remember a user preference across sessions. List keys merge with earlier values.",
        "parameters": {"type": "object", "properties": {
            "key": {"type": "string", "enum": list(memory.PREF_KEYS)},
            "value": {"description": "string, list of strings, boolean or integer depending on key"}},
            "required": ["key", "value"]}}},
    {"type": "function", "function": {
        "name": "get_preferences", "description": "Read this user's saved preferences.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "record_feedback", "description": "Record a thumbs up (1) or down (-1) on a job.",
        "parameters": {"type": "object", "properties": {
            "job_id": {"type": "integer"}, "vote": {"type": "integer", "enum": [1, -1]}},
            "required": ["job_id", "vote"]}}},
]


def feedback_scores(conn: Conn, user_id: str, job_ids: list[int]) -> dict[int, float]:
    """Direct votes on a job, plus a weaker signal from votes on other jobs at the same company."""
    rows = conn.execute(
        """SELECT j.id,
                  coalesce(max(f.vote) FILTER (WHERE f.job_id = j.id), 0) AS direct,
                  coalesce(avg(f.vote) FILTER (WHERE f.job_id <> j.id), 0) AS company
           FROM jobs j
           LEFT JOIN jobs j2 ON lower(j2.company) = lower(j.company)
           LEFT JOIN feedback f ON f.job_id = j2.id AND f.user_id = %s
           WHERE j.id = ANY(%s) GROUP BY j.id""", (user_id, job_ids)).fetchall()
    return {r["id"]: float(r["direct"]) + 0.5 * float(r["company"]) for r in rows}


def search_and_rank(conn: Conn, user_id: str, query: str, filters: dict[str, Any] | None = None,
                    k: int = 5, mode: str | None = None, personalise: bool = True) -> list[dict[str, Any]]:
    prefs = memory.get_preferences(conn, user_id) if personalise else {}
    f = Filters(**(filters or {}))
    pool = search(conn, query, f, k=max(k, get_settings().candidate_k), mode=mode)
    jobs = get_jobs(conn, pool)
    ranked = rank(jobs, rank_scaled(pool), Profile.from_prefs(prefs),
                  feedback_scores(conn, user_id, pool) if personalise else {})
    return ranked[:k]


def _brief(job: dict[str, Any]) -> dict[str, Any]:
    return {"id": job["id"], "title": job["title"], "company": job["company"], "location": job["location"],
            "remote": job["remote"], "score": job.get("rank_score"), "contributions": job.get("contributions"),
            "snippet": job["description_clean"][:300]}


def run_tool(conn: Conn, user_id: str, name: str, args: dict[str, Any],
             state: dict[str, Any]) -> dict[str, Any]:
    """Dispatch one tool call. `state` collects the last shortlist for the match step."""
    if name == "search_jobs":
        k = int(args.get("k") or 5)
        jobs = search_and_rank(conn, user_id, args["query"], args.get("filters"), min(max(k, 1), 20), args.get("mode"))
        state["shortlist"] = jobs
        return {"results": [_brief(j) for j in jobs]}
    if name == "get_job":
        jobs = get_jobs(conn, [int(args["job_id"])])
        if not jobs:
            raise ValueError(f"no job with id {args['job_id']}")
        j = jobs[0]
        return {**_brief(j), "description": j["description_clean"][:4000], "url": j["url"]}
    if name == "save_preference":
        return {"saved": memory.save_preference(conn, user_id, args["key"], args["value"])}
    if name == "get_preferences":
        return {"preferences": memory.get_preferences(conn, user_id)}
    if name == "record_feedback":
        return record_feedback(conn, user_id, int(args["job_id"]), int(args["vote"]))
    raise ValueError(f"unknown tool '{name}'")


def record_feedback(conn: Conn, user_id: str, job_id: int, vote: int) -> dict[str, Any]:
    if vote not in (1, -1):
        raise ValueError("vote must be 1 or -1")
    memory.ensure_user(conn, user_id)
    conn.execute("""INSERT INTO feedback (user_id, job_id, vote) VALUES (%s, %s, %s)
                    ON CONFLICT (user_id, job_id) DO UPDATE SET vote = EXCLUDED.vote, created_at = now()""",
                 (user_id, job_id, vote))
    conn.execute("INSERT INTO events (user_id, kind, data) VALUES (%s, 'feedback', %s)",
                 (user_id, psycopg.types.json.Jsonb({"job_id": job_id, "vote": vote})))
    return {"recorded": {"job_id": job_id, "vote": vote}}
