"""Human spot-check of the LLM judge: score 20 random samples yourself, judge scores hidden.

  python -m eval.spot_check [--split dev]
Reports exact agreement, agreement within 1 point, and mean absolute difference per criterion.
"""
import argparse
import json
import pathlib
import random
import statistics
import textwrap

from eval.evaldb import EVAL_URL

HERE = pathlib.Path(__file__).resolve().parent
CRITERIA = ("relevance", "specificity", "no_hallucination")


def ask(name: str) -> int:
    while True:
        a = input(f"  {name} 1-5: ").strip()
        if a in {"1", "2", "3", "4", "5"}:
            return int(a)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    ap.add_argument("--n", type=int, default=20)
    args = ap.parse_args()
    from app.db import connect

    path = HERE / "results" / f"generation_{args.split}.jsonl"
    samples = [json.loads(line) for line in open(path, encoding="utf-8")]
    samples = [s for s in samples if "error" not in s["judge"]]
    pick = random.Random(42).sample(samples, min(args.n, len(samples)))
    print((HERE / "rubric.md").read_text(encoding="utf-8"))
    human = []
    with connect(EVAL_URL) as conn:
        for i, s in enumerate(pick, 1):
            job = conn.execute("SELECT title, description_clean FROM jobs WHERE id = %s", (s["job_id"],)).fetchone()
            print("\n" + "=" * 78 + f"\n[{i}/{len(pick)}] REQUEST: {s['query']}\nJOB: {job['title']}")  # type: ignore[index]
            print(textwrap.fill(job["description_clean"][:1200].replace("\n", " "), 78))  # type: ignore[index]
            print("EXPLANATION:", json.dumps({k: s["match"][k] for k in ("reasons", "dealbreakers", "missing_skills")},
                                             indent=1, ensure_ascii=False))
            human.append({c: ask(c) for c in CRITERIA})
    lines = [f"# Judge vs human spot-check ({len(pick)} samples, seed 42, split {args.split})", "",
             "| Criterion | exact agreement | within 1 | mean abs diff |", "|---|---|---|---|"]
    for c in CRITERIA:
        d = [abs(h[c] - s["judge"][c]) for h, s in zip(human, pick, strict=True)]
        lines.append(f"| {c} | {sum(x == 0 for x in d) / len(d):.2f} | {sum(x <= 1 for x in d) / len(d):.2f} | "
                     f"{statistics.mean(d):.2f} |")
    (HERE / "results" / f"spot_check_{args.split}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with open(HERE / "results" / f"spot_check_{args.split}.jsonl", "w", encoding="utf-8") as f:
        for h, s in zip(human, pick, strict=True):
            f.write(json.dumps({"qid": s["qid"], "job_id": s["job_id"], "human": h, "judge": s["judge"]}) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
