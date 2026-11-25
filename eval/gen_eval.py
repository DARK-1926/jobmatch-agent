"""Generation eval: schema validity, retries, deterministic grounding, LLM rubric judge, latency, tokens.

  python -m eval.gen_eval [--split dev|test] [--limit N]
Needs LLM_API_KEY (generator = LLM_MODEL, judge = JUDGE_MODEL). Writes eval/results/generation_<split>.md
and eval/results/generation_<split>.jsonl (every sample, for the 20-sample human spot-check).
"""
import argparse
import datetime as dt
import json
import pathlib
import random
import statistics
import subprocess
import time
from typing import Any

from app.agent.matcher import explain_matches
from app.config import get_settings
from app.db import connect
from app.llm import make_client
from app.retrieval.search import get_jobs
from eval.evaldb import EVAL_URL
from eval.label import QUERIES, read_jsonl
from eval.run_eval import run_system

HERE = pathlib.Path(__file__).resolve().parent
RUBRIC = (HERE / "rubric.md").read_text(encoding="utf-8")


def judge(client: Any, model: str, request: str, job_text: str, match: dict[str, Any]) -> dict[str, Any]:
    prompt = (f"{RUBRIC}\n\nUSER REQUEST: {request}\n\nJOB TEXT:\n{job_text[:3000]}\n\n"
              f"EXPLANATION TO SCORE:\n{json.dumps({k: match[k] for k in ('reasons', 'dealbreakers', 'missing_skills')})}")
    for attempt in range(3):
        try:
            r = client.chat.completions.create(model=model, messages=[{"role": "user", "content": prompt}],
                                               response_format={"type": "json_object"}, temperature=0)
            d = json.loads(r.choices[0].message.content)
            return {k: int(d[k]) for k in ("relevance", "specificity", "no_hallucination")} | {"comment": d.get("comment", "")}
        except Exception as e:  # count, back off, try again; never invent a score
            last = e
            time.sleep(5 * (attempt + 1))
    return {"error": str(last)[:200]}


def pct(v: list[float], p: float) -> float:
    v = sorted(v)
    return v[int(p * (len(v) - 1))] if v else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--k", type=int, default=3, help="jobs explained per query")
    ap.add_argument("--judge-max", type=int, default=20, help="judge at most this many samples (free-tier quotas)")
    args = ap.parse_args()
    s = get_settings()
    client = make_client()
    from openai import OpenAI

    judge_client = OpenAI(base_url=s.judge_base_url, api_key=s.judge_api_key or s.llm_api_key, timeout=60, max_retries=2)
    queries = [q for q in read_jsonl(QUERIES) if q["split"] == args.split]
    queries = queries[: args.limit] if args.limit else queries

    samples: list[dict[str, Any]] = []
    calls: list[dict[str, Any]] = []
    api_errors: list[str] = []
    with connect(EVAL_URL) as conn:
        for q in queries:
            jobs = get_jobs(conn, run_system(conn, q, "hybrid+personal")[: args.k])
            try:
                res = explain_matches(client, jobs, q["profile"], q["text"])
            except Exception as e:  # e.g. quota exhausted: record it and go on, never invent a result
                api_errors.append(f"{q['qid']}: {type(e).__name__}")
                continue
            calls.append(res)
            texts = {j["id"]: f"{j['title']}\n{j['description_clean']}" for j in jobs}
            for m in res["matches"]:
                samples.append({"qid": q["qid"], "query": q["text"], "job_id": m["job_id"], "match": m,
                                "text": texts[m["job_id"]], "judge": {"error": "not judged"}})
    # Judge a fixed random subset (seed 42) so the run fits free-tier daily quotas.
    for x in random.Random(42).sample(samples, min(args.judge_max, len(samples))):
        x["judge"] = judge(judge_client, s.judge_model, x["query"], x["text"], x["match"])
        time.sleep(4)  # the free tier allows only a few requests per minute
    for x in samples:
        x.pop("text")

    n = len(calls)
    valid = sum(1 for c in calls if not c["failed"])
    retries = sum(c["retries"] for c in calls)
    quotes = sum(c["grounding"]["quotes"] for c in calls)
    grounded = sum(c["grounding"]["grounded"] for c in calls)
    lat = [c["latency_ms"] for c in calls]
    toks = [c["tokens"] for c in calls]
    judged = [x["judge"] for x in samples if "error" not in x["judge"]]
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M UTC")

    md = [f"# Generation eval: {args.split} split", "",
          f"Command: `python -m eval.gen_eval --split {args.split}` · {stamp} · commit {commit} · "
          f"generator {s.llm_model} · judge {s.judge_model} · {n} queries × top-{args.k} jobs", "",
          "| Metric | Value |", "|---|---|",
          f"| Schema-valid calls (after retries) | {valid}/{n} = {valid / n:.3f} |" if n else "| Schema-valid | not run |",
          f"| Retries used (total) | {retries} |",
          f"| Calls failed after 2 retries | {n - valid} |",
          f"| Evidence quotes grounded verbatim | {grounded}/{quotes} = {grounded / quotes:.3f} |" if quotes else
          "| Grounded quotes | none produced |",
          f"| Match-call latency p50 / p95 | {pct(lat, .5):.0f} ms / {pct(lat, .95):.0f} ms |",
          f"| Tokens per match call (mean) | {statistics.mean(toks):.0f} |" if toks else "| Tokens | not run |",
          f"| Queries lost to API errors | {len(api_errors)} {api_errors[:5]} |",
          f"| Judge scores obtained | {len(judged)}/{min(args.judge_max, len(samples))} sampled (of {len(samples)}) |"]
    for k in ("relevance", "specificity", "no_hallucination"):
        if judged:
            md.append(f"| Judge mean {k} (1-5) | {statistics.mean(j[k] for j in judged):.2f} |")
    md.append("\nCost: token counts above; per-token price depends on the provider/tier and is not computed here.")
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    (out / f"generation_{args.split}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    with open(out / f"generation_{args.split}.jsonl", "w", encoding="utf-8") as f:
        for x in samples:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
