"""`make eval`: retrieval metrics (with bootstrap CIs) + ablations, from the frozen snapshot.

  python -m eval.run_eval                # dev split + all ablations (tuning happens here)
  python -m eval.run_eval --split test   # report the chosen config on test, once
Human labels only (labeler == "human"); "llm" and "script" labels are reported separately if present.
Writes eval/results/retrieval_<split>.md and .json, and a row in eval_runs.
"""
import argparse
import datetime as dt
import json
import pathlib
import statistics
import subprocess
import time
from typing import Any

from psycopg.types.json import Jsonb

from app.config import get_settings
from app.db import connect
from app.ranking import Profile, rank, rank_scaled
from app.retrieval.search import Filters, get_jobs, search
from eval.evaldb import EVAL_URL, build
from eval.label import LABELS, QUERIES, read_jsonl
from eval.metrics import bootstrap_ci, mrr, ndcg_at_k, recall_at_k

RESULTS = pathlib.Path(__file__).resolve().parent / "results"
MODEL_B = "sentence-transformers/all-MiniLM-L6-v2"


def load_labels(labeler: str) -> dict[str, dict[int, int]]:
    grades: dict[str, dict[int, int]] = {}
    for lab in read_jsonl(LABELS):
        if lab["labeler"] == labeler:
            grades.setdefault(lab["qid"], {})[lab["job_id"]] = lab["grade"]
    return grades


def run_system(conn: Any, q: dict[str, Any], system: str, rrf_k: int | None = None) -> list[int]:
    if system == "hybrid+personal":
        pool = search(conn, q["text"], Filters(), k=get_settings().candidate_k, mode="hybrid", rrf_k=rrf_k)
        ranked = rank(get_jobs(conn, pool), rank_scaled(pool), Profile.from_prefs(q["profile"]))
        return [j["id"] for j in ranked[:10]]
    return search(conn, q["text"], Filters(), k=10, mode=system, rrf_k=rrf_k)


def score_system(conn: Any, queries: list[dict[str, Any]], grades: dict[str, dict[int, int]], system: str,
                 rrf_k: int | None = None) -> dict[str, Any]:
    per: dict[str, list[float]] = {"recall@5": [], "recall@10": [], "ndcg@10": [], "mrr": []}
    unjudged, lat = 0, []
    for q in queries:
        g = grades[q["qid"]]
        t = time.perf_counter()
        ranked = run_system(conn, q, system, rrf_k)
        lat.append((time.perf_counter() - t) * 1000)
        unjudged += sum(1 for d in ranked[:10] if d not in g)
        per["recall@5"].append(recall_at_k(ranked, g, 5))
        per["recall@10"].append(recall_at_k(ranked, g, 10))
        per["ndcg@10"].append(ndcg_at_k(ranked, g, 10))
        per["mrr"].append(mrr(ranked, g))
    out: dict[str, Any] = {name: bootstrap_ci(v) for name, v in per.items()}
    out["unjudged@10"] = unjudged / (10 * len(queries))  # share of top-10 never labelled (counted as not relevant)
    out["p50_ms"] = statistics.median(lat)
    return out


def fmt(ci: tuple[float, float, float]) -> str:
    return f"{ci[0]:.3f} [{ci[1]:.3f}, {ci[2]:.3f}]"


def table(rows: dict[str, dict[str, Any]], title: str) -> str:
    lines = [f"### {title}", "", "| System | Recall@5 | Recall@10 | nDCG@10 | MRR | unjudged@10 | p50 ms |",
             "|---|---|---|---|---|---|---|"]
    for name, m in rows.items():
        lines.append(f"| {name} | {fmt(m['recall@5'])} | {fmt(m['recall@10'])} | {fmt(m['ndcg@10'])} | "
                     f"{fmt(m['mrr'])} | {m['unjudged@10']:.2f} | {m['p50_ms']:.1f} |")
    return "\n".join(lines) + "\n"


def ef_search_ablation(conn: Any, queries: list[dict[str, Any]]) -> str:
    """HNSW recall vs exact search, and latency, for several ef_search values. Needs no labels."""
    from app.embed import embed

    sql = "SELECT id FROM jobs ORDER BY embedding <=> %(v)s LIMIT 10"
    vecs = embed([q["text"] for q in queries], is_query=True)
    conn.execute("SET LOCAL enable_seqscan = off")  # force the HNSW index (planner prefers exact at ~1k rows)
    conn.execute("SET LOCAL enable_bitmapscan = off")
    exact = []
    conn.execute("SET LOCAL enable_indexscan = off")
    conn.execute("SET LOCAL enable_seqscan = on")
    for v in vecs:
        exact.append({r["id"] for r in conn.execute(sql, {"v": v}).fetchall()})
    conn.execute("SET LOCAL enable_indexscan = on")
    conn.execute("SET LOCAL enable_seqscan = off")
    plan = "\n".join(r["QUERY PLAN"] for r in conn.execute("EXPLAIN " + sql, {"v": vecs[0]}).fetchall())
    lines = ["### HNSW ef_search vs recall and latency (overlap with exact top-10)", "",
             f"Plan used: `{'jobs_embedding_hnsw' if 'hnsw' in plan else 'NOT HNSW'}`", "",
             "| ef_search | recall vs exact@10 | p50 ms | p95 ms |", "|---|---|---|---|"]
    for ef in (10, 20, 40, 100, 200):
        conn.execute(f"SET LOCAL hnsw.ef_search = {ef}")
        rec, lat = [], []
        for v, ex in zip(vecs, exact, strict=True):
            t = time.perf_counter()
            got = {r["id"] for r in conn.execute(sql, {"v": v}).fetchall()}
            lat.append((time.perf_counter() - t) * 1000)
            rec.append(len(got & ex) / len(ex))
        lat.sort()
        lines.append(f"| {ef} | {statistics.mean(rec):.3f} | {statistics.median(lat):.2f} | "
                     f"{lat[int(0.95 * (len(lat) - 1))]:.2f} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--skip-model-b", action="store_true")
    ap.add_argument("--labeler", default="human", choices=["human", "script", "llm"],
                    help="whose labels drive the main tables; anything but human is flagged in every title")
    args = ap.parse_args()

    s = get_settings()
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M UTC")
    queries = [q for q in read_jsonl(QUERIES) if q["split"] == args.split]
    human = load_labels(args.labeler)
    queries = [q for q in queries if q["qid"] in human]
    if not queries:
        raise SystemExit(f"No {args.labeler} labels for this split yet. Run `python -m eval.label` first.")

    md = [f"# Retrieval eval: {args.split} split ({args.labeler} labels)", "",
          f"Command: `python -m eval.run_eval --split {args.split} --labeler {args.labeler}` · date {stamp} · commit {commit} · "
          f"{len(queries)} queries · {args.labeler} labels · snapshot eval/snapshot (META.json) · "
          f"model {s.embed_model} · RRF k={s.rrf_k}", "",
          "Values: mean [95% bootstrap CI over queries, 2000 resamples, seed 0]. Unjudged results count as not relevant.",
          ""]
    result: dict[str, Any] = {}
    build(s.embed_model)
    with connect(EVAL_URL) as conn:
        main_rows = {sys_: score_system(conn, queries, human, sys_)
                     for sys_ in ("dense", "keyword", "hybrid", "hybrid+personal")}
        md.append(table(main_rows, "Main systems"))
        result["main"] = main_rows
        if args.split == "dev":  # tuning and ablations only on dev
            rrf_rows = {f"hybrid k={k}": score_system(conn, queries, human, "hybrid", rrf_k=k) for k in (1, 10, 30, 60, 100)}
            md.append(table(rrf_rows, "Ablation: RRF k (dev)"))
            result["rrf_k"] = rrf_rows
            md.append(ef_search_ablation(conn, queries))
        for other in [x for x in ("human", "llm", "script") if x != args.labeler]:
            alt = load_labels(other)
            if alt and all(q["qid"] in alt for q in queries):
                rows = {sys_: score_system(conn, queries, alt, sys_) for sys_ in ("dense", "keyword", "hybrid")}
                md.append(table(rows, f"Same systems scored with {other} labels (reported separately, not used for decisions)"))
    if args.split == "dev" and not args.skip_model_b:
        build(MODEL_B)
        with connect(EVAL_URL) as conn:
            b_rows = {f"{m} ({MODEL_B.split('/')[-1]})": score_system(conn, queries, human, m) for m in ("dense", "hybrid")}
        a_rows = {f"{m} ({s.embed_model.split('/')[-1]})": main_rows[m] for m in ("dense", "hybrid")}
        md.append(table({**a_rows, **b_rows}, "Ablation: embedding model A vs B (dev). Pool came from model A, "
                                               "so B has more unjudged results and is biased down"))
        result["model_b"] = b_rows
        build(s.embed_model)  # leave the eval DB on the default model

    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"retrieval_{args.split}_{args.labeler}.md").write_text("\n".join(md), encoding="utf-8")
    (RESULTS / f"retrieval_{args.split}_{args.labeler}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    with connect() as conn:  # record the run in the live DB's eval_runs table
        conn.execute("INSERT INTO eval_runs (git_commit, kind, config, metrics) VALUES (%s, %s, %s, %s)",
                     (commit, f"retrieval_{args.split}_{args.labeler}",
                      Jsonb({"model": s.embed_model, "rrf_k": s.rrf_k}), Jsonb(result)))
    print("\n".join(md))


if __name__ == "__main__":
    main()
