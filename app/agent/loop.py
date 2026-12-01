"""The agent loop: model picks tools, we run them, feed results back, stop at an iteration cap."""
import json
import logging
import time
from typing import Any

from psycopg.types.json import Jsonb

from app.agent import memory
from app.agent.matcher import explain_matches
from app.agent.tools import TOOL_SPECS, run_tool
from app.config import get_settings
from app.db import Conn

log = logging.getLogger("agent")

SYSTEM = """You help a user find jobs from a live index of real postings.
- Call get_preferences first. When the user states a lasting preference (role, skills, location, remote,
  seniority, minimum salary, companies to avoid), call save_preference.
- Call search_jobs to find jobs; never invent jobs. Use filters only when the user asked for them.
- Answer in 2-4 short sentences. Match cards with reasons are shown separately, so do not list every job."""


def run_agent(conn: Conn, client: Any, user_id: str, text: str,
              request_id: str = "", max_iterations: int | None = None,
              model: str | None = None) -> dict[str, Any]:
    s = get_settings()
    cap = max_iterations or s.agent_max_iterations
    memory.ensure_user(conn, user_id)
    conv_id = memory.get_or_create_conversation(conn, user_id)
    summary, history = memory.load_history(conn, conv_id)
    memory.add_message(conn, conv_id, "user", text)

    msgs: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM}]
    if summary:
        msgs.append({"role": "system", "content": f"Summary of earlier conversation: {summary}"})
    msgs += history + [{"role": "user", "content": text}]

    state: dict[str, Any] = {"shortlist": []}
    tool_log: list[dict[str, Any]] = []
    reply, tokens, hit_cap = "", 0, True
    t0 = time.perf_counter()
    for _ in range(cap):
        resp = client.chat.completions.create(model=model or s.llm_model, messages=msgs, tools=TOOL_SPECS, temperature=0.2)
        u = getattr(resp, "usage", None)
        tokens += int((getattr(u, "prompt_tokens", 0) or 0) + (getattr(u, "completion_tokens", 0) or 0)) if u else 0
        msg = resp.choices[0].message
        if not msg.tool_calls:
            reply, hit_cap = msg.content or "", False
            break
        msgs.append(_assistant_turn(msg))
        for call in msg.tool_calls:
            result = _run_logged(conn, user_id, conv_id, request_id, call.function.name,
                                 call.function.arguments, state, tool_log)
            msgs.append({"role": "tool", "tool_call_id": call.id, "name": call.function.name,
                         "content": json.dumps(result, default=str)[:6000]})
    if hit_cap:
        reply = reply or "I stopped after the maximum number of steps. Here is what I found so far."

    match = explain_matches(client, state["shortlist"], memory.get_preferences(conn, user_id), text, model=model)
    memory.add_message(conn, conv_id, "assistant", reply)
    memory.roll_summary(conn, conv_id, keep=s.history_turns, summarize=memory.simple_summary)

    latency_ms = int((time.perf_counter() - t0) * 1000)
    conn.execute("INSERT INTO events (user_id, kind, data) VALUES (%s, 'chat', %s)", (user_id, Jsonb({
        "tool_calls": len(tool_log), "hit_cap": hit_cap, "latency_ms": latency_ms,
        "tokens": tokens + match["tokens"], "match_retries": match["retries"], "match_failed": match["failed"],
        "quotes": match["grounding"]["quotes"], "grounded": match["grounding"]["grounded"]})))
    cards = _cards(state["shortlist"], match["matches"])
    return {"reply": reply, "matches": cards, "tool_calls": tool_log, "hit_cap": hit_cap,
            "match_retries": match["retries"], "match_failed": match["failed"], "grounding": match["grounding"],
            "latency_ms": latency_ms}


def _assistant_turn(msg: Any) -> dict[str, Any]:
    """The model's tool-call message, sent back unchanged. Gemini 3.x attaches a hidden thought_signature
    to each tool call and rejects the next request (400) if it is missing, so never rebuild it by hand."""
    if hasattr(msg, "model_dump"):  # real OpenAI SDK object
        return msg.model_dump(exclude_none=True)
    return {"role": "assistant", "content": msg.content or "",  # FakeLLM (tests)
            "tool_calls": [{"id": c.id, "type": "function",
                            "function": {"name": c.function.name, "arguments": c.function.arguments}}
                           for c in msg.tool_calls]}


def _run_logged(conn: Conn, user_id: str, conv_id: int, request_id: str, name: str,
                raw_args: str, state: dict[str, Any], tool_log: list[dict[str, Any]]) -> dict[str, Any]:
    t = time.perf_counter()
    error = None
    try:
        args = json.loads(raw_args or "{}")
        with conn.transaction():  # savepoint: a failing tool must not abort the whole turn's writes
            result = run_tool(conn, user_id, name, args, state)
    except Exception as e:  # errors go back to the model so it can correct itself
        args, error = {"raw": raw_args}, f"{type(e).__name__}: {e}"
        result = {"error": error}
    ms = int((time.perf_counter() - t) * 1000)
    conn.execute("""INSERT INTO tool_calls (conversation_id, request_id, tool, arguments, result_preview, error, latency_ms)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                 (conv_id, request_id, name, Jsonb(args if isinstance(args, dict) else {"value": args}),
                  json.dumps(result, default=str)[:500], error, ms))
    log.info("tool_call", extra={"tool": name, "latency_ms": ms, "error": error, "request_id": request_id})
    tool_log.append({"tool": name, "args": args, "error": error, "latency_ms": ms})
    return result


def _cards(shortlist: list[dict[str, Any]], matches: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id = {m["job_id"]: m for m in matches}
    return [{"job_id": j["id"], "title": j["title"], "company": j["company"], "location": j["location"],
             "remote": j["remote"], "url": j["url"], "source": j["source"], "attribution": j["attribution"],
             "rank_score": j["rank_score"], "contributions": j["contributions"], "explanation": by_id.get(j["id"])}
            for j in shortlist]
