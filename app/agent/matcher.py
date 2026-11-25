"""Turn a shortlist into validated MatchResults with grounded evidence quotes."""
import json
import time
from typing import Any

from pydantic import ValidationError

from app.config import get_settings
from app.schemas import MatchList, MatchResult, grounding_report

MATCH_PROMPT = """You explain why jobs match a candidate. For EACH job return an object with:
job_id (int), score (0-100), reasons (1-3 items of {{claim, evidence_quote}}), dealbreakers (list of str),
missing_skills (list of str).
Rules: evidence_quote MUST be copied word for word from that job's text (a short phrase, max 25 words).
Do not invent facts. If something the user wants is absent, put it in dealbreakers or missing_skills.
Return only JSON: {{"matches": [...]}}.

USER PREFERENCES: {prefs}
USER REQUEST: {request}
JOBS_JSON:{jobs}"""


def explain_matches(client: Any, jobs: list[dict[str, Any]], prefs: dict[str, Any], request: str,
                    model: str | None = None, max_retries: int = 2) -> dict[str, Any]:
    """Returns {matches, retries, failed, grounding, latency_ms, tokens}. Never raises on bad JSON."""
    if not jobs:
        return {"matches": [], "retries": 0, "failed": False, "grounding": {"quotes": 0, "grounded": 0},
                "latency_ms": 0, "tokens": 0}
    payload = [{"id": j["id"], "title": j["title"], "text": j["description_clean"][:3000]} for j in jobs]
    messages: list[dict[str, Any]] = [{"role": "user", "content": MATCH_PROMPT.format(
        prefs=json.dumps(prefs), request=request, jobs=json.dumps(payload))}]
    texts = {j["id"]: f"{j['title']}\n{j['description_clean']}" for j in jobs}
    t0, tokens, retries = time.perf_counter(), 0, 0
    parsed: MatchList | None = None
    for attempt in range(max_retries + 1):
        resp = client.chat.completions.create(model=model or get_settings().llm_model, messages=messages,
                                              response_format={"type": "json_object"}, temperature=0)
        tokens += _tokens(resp)
        content = resp.choices[0].message.content or ""
        try:
            parsed = MatchList.model_validate_json(_strip_fences(content))
            break
        except ValidationError as e:
            if attempt == max_retries:
                break  # out of retries: counted as a failure by the caller
            retries += 1
            # Feed the exact validation error back so the model can fix its own output.
            messages += [{"role": "assistant", "content": content},
                         {"role": "user", "content": f"Invalid output: {e.errors()[:5]}. Return corrected JSON only."}]
    matches: list[MatchResult] = []
    total = {"quotes": 0, "grounded": 0}
    for m in (parsed.matches if parsed else []):
        if m.job_id not in texts:
            continue  # model referenced a job we did not give it
        g = grounding_report(m, texts[m.job_id])
        total = {k: total[k] + g[k] for k in total}
        matches.append(m)
    return {"matches": [_with_flags(m, texts[m.job_id]) for m in matches], "retries": retries,
            "failed": parsed is None, "grounding": total,
            "latency_ms": int((time.perf_counter() - t0) * 1000), "tokens": tokens}


def _with_flags(m: MatchResult, text: str) -> dict[str, Any]:
    from app.schemas import quote_is_grounded

    d = m.model_dump()
    for r in d["reasons"]:
        r["grounded"] = quote_is_grounded(r["evidence_quote"], text)
    return d


def _strip_fences(s: str) -> str:
    s = s.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else s
        s = s.rsplit("```", 1)[0]
    return s


def _tokens(resp: Any) -> int:
    u = getattr(resp, "usage", None)
    return int((getattr(u, "prompt_tokens", 0) or 0) + (getattr(u, "completion_tokens", 0) or 0)) if u else 0
