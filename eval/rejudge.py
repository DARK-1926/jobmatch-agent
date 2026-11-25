"""Judge samples that have no judge score yet (e.g. after a quota error), without regenerating.

  python -m eval.rejudge eval/results/generation_test_gemma4-e2b.jsonl [--max 20]
Keeps the same seeded subset as gen_eval (seed 42), so re-runs fill gaps instead of picking new samples.
Prints the judge summary; the .md file's judge rows should be refreshed from this output.
"""
import argparse
import json
import pathlib
import random
import statistics
import time

from openai import OpenAI

from app.config import get_settings
from app.db import connect
from eval.evaldb import EVAL_URL
from eval.gen_eval import judge


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--max", type=int, default=20)
    args = ap.parse_args()
    s = get_settings()
    client = OpenAI(base_url=s.judge_base_url, api_key=s.judge_api_key or s.llm_api_key, timeout=60, max_retries=2)
    path = pathlib.Path(args.path)
    samples = [json.loads(line) for line in open(path, encoding="utf-8")]
    subset = random.Random(42).sample(range(len(samples)), min(args.max, len(samples)))
    with connect(EVAL_URL) as conn:
        for i in subset:
            x = samples[i]
            if "error" not in x["judge"]:
                continue  # already scored
            row = conn.execute("SELECT title, description_clean FROM jobs WHERE id = %s", (x["job_id"],)).fetchone()
            text = f"{row['title']}\n{row['description_clean']}"  # type: ignore[index]
            x["judge"] = judge(client, s.judge_model, x["query"], text, x["match"]) | {"judge_model": s.judge_model}
            time.sleep(4)
    with open(path, "w", encoding="utf-8") as f:
        for x in samples:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    judged = [samples[i]["judge"] for i in subset if "error" not in samples[i]["judge"]]
    models = sorted({j.get("judge_model", "gemini-3.5-flash") for j in judged})
    print(f"| Judge scores obtained | {len(judged)}/{len(subset)} sampled (of {len(samples)}); judge model(s): {models} |")
    for k in ("relevance", "specificity", "no_hallucination"):
        if judged:
            print(f"| Judge mean {k} (1-5) | {statistics.mean(j[k] for j in judged):.2f} |")


if __name__ == "__main__":
    main()
