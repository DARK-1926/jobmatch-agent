"""Pooling labeller. For each query: union of the top-10 from dense, keyword, hybrid and
hybrid+personalisation (the 4th list avoids unfairly penalising personalisation with unjudged
results; see docs/EVAL.md), shuffled, method hidden. You grade each job 0 (not relevant), 1 (partly) or 2 (relevant).

Usage:  python -m eval.label            (resumes where you stopped; q = save and quit)
        python -m eval.label --split test  (only the test-split queries)
        python -m eval.label --pool      (only build eval/pools.jsonl, no prompts)
Labels are appended to eval/labels.jsonl with labeler "human".
"""
import json
import pathlib
import random
import sys
import textwrap
import time

from app.config import get_settings
from app.db import connect
from app.retrieval.search import search
from eval.evaldb import EVAL_URL, build

HERE = pathlib.Path(__file__).resolve().parent
QUERIES, POOLS, LABELS = HERE / "queries.jsonl", HERE / "pools.jsonl", HERE / "labels.jsonl"


def read_jsonl(path: pathlib.Path) -> list[dict]:  # type: ignore[type-arg]
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def build_pools() -> list[dict]:  # type: ignore[type-arg]
    """Pools are frozen once, so later code changes cannot change what was labelled."""
    pools = read_jsonl(POOLS)
    if pools:
        return pools
    from eval.run_eval import run_system  # local import: run_eval imports this module

    build(get_settings().embed_model)
    out = []
    with connect(EVAL_URL) as conn:
        for q in read_jsonl(QUERIES):
            ids: set[int] = set()
            for mode in ("dense", "keyword", "hybrid"):
                ids |= set(search(conn, q["text"], k=10, mode=mode))
            ids |= set(run_system(conn, q, "hybrid+personal"))
            pool = sorted(ids)
            random.Random(q["qid"]).shuffle(pool)  # hide which method found what
            out.append({"qid": q["qid"], "job_ids": pool})
    with open(POOLS, "w", encoding="utf-8") as f:
        for p in out:
            f.write(json.dumps(p) + "\n")
    return out


def main() -> None:
    pools = build_pools()
    if "--pool" in sys.argv:
        print(f"pools: {len(pools)} queries, {sum(len(p['job_ids']) for p in pools)} judgments needed")
        return
    queries = {q["qid"]: q for q in read_jsonl(QUERIES)}
    if "--split" in sys.argv:  # e.g. --split test: label only that half of the queries
        want = sys.argv[sys.argv.index("--split") + 1]
        pools = [p for p in pools if queries[p["qid"]]["split"] == want]
    done = {(lab["qid"], lab["job_id"]) for lab in read_jsonl(LABELS) if lab["labeler"] == "human"}
    jobs = {}
    with connect(EVAL_URL) as conn:
        for r in conn.execute("SELECT id, title, company, location, remote, description_clean FROM jobs"):
            jobs[r["id"]] = r
    total = sum(len(p["job_ids"]) for p in pools)
    with open(LABELS, "a", encoding="utf-8") as out:
        for p in pools:
            q = queries[p["qid"]]
            todo = [j for j in p["job_ids"] if (p["qid"], j) not in done]
            for job_id in todo:
                j = jobs[job_id]
                print("\n" + "=" * 78)
                print(f"[{len(done) + 1}/{total}]  QUERY: {q['text']}")
                print(f"JOB: {j['title']}  |  {j['company']}  |  {j['location']}{'  |  remote' if j['remote'] else ''}")
                print(textwrap.fill(j["description_clean"][:500].replace("\n", " "), 78))
                while True:
                    a = input("grade 0/1/2 (q=quit): ").strip().lower()
                    if a in ("0", "1", "2", "q"):
                        break
                if a == "q":
                    print(f"saved. {len(done)}/{total} done.")
                    return
                out.write(json.dumps({"qid": p["qid"], "job_id": job_id, "grade": int(a), "labeler": "human",
                                      "ts": int(time.time())}) + "\n")
                out.flush()
                done.add((p["qid"], job_id))
    print(f"all {total} judgments done.")


if __name__ == "__main__":
    main()
