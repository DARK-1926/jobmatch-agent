"""LLM client: any OpenAI-compatible endpoint, or a scripted FakeLLM for tests and offline demos."""
import json
import re
from types import SimpleNamespace as NS
from typing import Any

from app.config import get_settings


def make_client() -> Any:
    s = get_settings()
    if s.llm_backend == "fake":
        return FakeLLM()
    from openai import OpenAI

    # The SDK retries 429/5xx with backoff; timeout stops a hung request from blocking a worker.
    return OpenAI(base_url=s.llm_base_url, api_key=s.llm_api_key or "missing",
                  timeout=s.llm_timeout_s, max_retries=s.llm_max_retries)


def make_fallback_client() -> Any:
    """Second provider (default: another Gemini model). None when no fallback is configured."""
    s = get_settings()
    if s.llm_backend == "fake" or not s.llm_fallback_base_url:
        return None
    from openai import OpenAI

    return OpenAI(base_url=s.llm_fallback_base_url, api_key=s.llm_fallback_api_key or s.llm_api_key or "none",
                  timeout=s.llm_timeout_s, max_retries=1)


def _resp(content: str | None = None, tool_calls: list[NS] | None = None) -> NS:
    msg = NS(content=content, tool_calls=tool_calls or None, role="assistant")
    return NS(choices=[NS(message=msg, finish_reason="tool_calls" if tool_calls else "stop")],
              usage=NS(prompt_tokens=0, completion_tokens=0))


class FakeLLM:
    """Deterministic stand-in with the same .chat.completions.create() shape.

    Agent turn: get_preferences -> search_jobs(user text) -> short final answer.
    Match turn (JSON requested): quotes the first sentence of each job so grounding passes.
    """

    def __init__(self, bad_json_first: int = 0, always_call_tools: bool = False) -> None:
        self.bad_json_first = bad_json_first  # return invalid JSON this many times (tests retries)
        self.always_call_tools = always_call_tools  # never stop (tests the iteration cap)
        self.calls = 0
        self.chat = NS(completions=NS(create=self.create))

    def create(self, model: str, messages: list[dict[str, Any]], **kw: Any) -> NS:
        self.calls += 1
        if kw.get("response_format"):
            return self._match(messages)
        used = [m.get("name") for m in messages if m.get("role") == "tool"]
        user = next(m["content"] for m in reversed(messages) if m["role"] == "user")
        if self.always_call_tools:
            return _resp(tool_calls=[_call(f"c{self.calls}", "get_preferences", {})])
        if "get_preferences" not in used:
            calls = [_call("c1", "get_preferences", {})]
            if "remote" in user.lower():
                calls.append(_call("c0", "save_preference", {"key": "remote", "value": True}))
            return _resp(tool_calls=calls)
        if "search_jobs" not in used:
            return _resp(tool_calls=[_call("c2", "search_jobs", {"query": user, "k": 5})])
        return _resp(content="Here are the best matches I found.")

    def _match(self, messages: list[dict[str, Any]]) -> NS:
        if self.bad_json_first > 0:
            self.bad_json_first -= 1
            return _resp(content='{"matches": [{"job_id": "oops"}]}')
        prompt = next(m["content"] for m in messages if "JOBS_JSON:" in str(m.get("content")))
        jobs = json.loads(prompt.split("JOBS_JSON:", 1)[1])
        out = []
        for j in jobs:
            first = re.split(r"(?<=[.!?])\s", j["text"].strip(), maxsplit=1)[0][:150] or j["title"]
            out.append({"job_id": j["id"], "score": 70,
                        "reasons": [{"claim": f"The role is {j['title']}", "evidence_quote": first}],
                        "dealbreakers": [], "missing_skills": []})
        return _resp(content=json.dumps({"matches": out}))


def _call(cid: str, name: str, args: dict[str, Any]) -> NS:
    return NS(id=cid, type="function", function=NS(name=name, arguments=json.dumps(args)))
