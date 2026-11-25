"""Freeze the current active jobs into eval/snapshot/jobs.jsonl so evals are reproducible.

The live index keeps changing; evaluation always runs against this frozen copy, loaded into
its own database (EVAL_DATABASE_URL), never the live one.
"""
import json
import pathlib
import subprocess

from app.db import connect

SNAP = pathlib.Path(__file__).resolve().parent / "snapshot"
FIELDS = ("id", "source", "external_id", "title", "company", "location", "remote", "seniority",
          "salary_min", "salary_max", "tags", "url", "description_clean")


def export() -> int:
    SNAP.mkdir(exist_ok=True)
    with connect() as conn:
        rows = conn.execute(
            """SELECT j.id, s.name AS source, j.external_id, j.title, j.company, j.location, j.remote, j.seniority,
                      j.salary_min, j.salary_max, j.tags, j.url, j.description_clean
               FROM jobs j JOIN sources s ON s.id = j.source_id WHERE j.is_active ORDER BY j.id""").fetchall()
    with open(SNAP / "jobs.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({k: r[k] for k in FIELDS}, ensure_ascii=False) + "\n")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    (SNAP / "META.json").write_text(json.dumps({"jobs": len(rows), "git_commit": commit}, indent=2))
    return len(rows)


def load_jobs() -> list[dict]:  # type: ignore[type-arg]
    with open(SNAP / "jobs.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


if __name__ == "__main__":
    print("exported", export(), "jobs to", SNAP / "jobs.jsonl")
