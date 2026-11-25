"""Build a separate database from the frozen snapshot, with embeddings cached per model.

Keeps job ids identical to the snapshot so labels (qid, job_id) stay valid.
"""
import os
import pathlib

import numpy as np
import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from app.embed import embed
from app.ingest.pipeline import embed_text
from app.migrate import migrate
from eval.snapshot import SNAP, load_jobs

EVAL_URL = os.environ.get("EVAL_DATABASE_URL", "postgresql://jobmatch:jobmatch@localhost:55433/jobmatch_eval")


def _emb_cache(model: str) -> pathlib.Path:
    return SNAP / f"emb_{model.replace('/', '__')}.npy"


def embeddings_for(model: str, jobs: list[dict]) -> np.ndarray:  # type: ignore[type-arg]
    path = _emb_cache(model)
    if path.exists():
        arr = np.load(path)
        if arr.shape[0] == len(jobs):
            return arr
    texts = [embed_text(j["title"], j["company"], j["location"], j["tags"], j["description_clean"]) for j in jobs]
    arr = np.stack(embed(texts, model=model)).astype(np.float32)
    np.save(path, arr)
    return arr


def build(model: str) -> str:
    """(Re)create the eval DB for one embedding model. Returns its URL."""
    jobs = load_jobs()
    vecs = embeddings_for(model, jobs)
    base, name = EVAL_URL.rsplit("/", 1)
    with psycopg.connect(f"{base}/postgres", autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        c.execute(f'CREATE DATABASE "{name}"')
    migrate(EVAL_URL)
    dim = vecs.shape[1]
    with psycopg.connect(EVAL_URL, row_factory=dict_row) as c:
        register_vector(c)
        if dim != 384:  # model B may have another dimension: resize the column and index
            c.execute("DROP INDEX jobs_embedding_hnsw")
            c.execute(f"ALTER TABLE jobs ALTER COLUMN embedding TYPE vector({dim})")
            c.execute("CREATE INDEX jobs_embedding_hnsw ON jobs USING hnsw (embedding vector_cosine_ops)")
        src = {}
        for name_ in sorted({j["source"] for j in jobs}):
            src[name_] = c.execute("INSERT INTO sources (name, base_url, attribution) VALUES (%s, '', '') RETURNING id",
                                   (name_,)).fetchone()["id"]  # type: ignore[index]
        with c.cursor() as cur:
            cur.executemany(
                """INSERT INTO jobs (id, source_id, external_id, title, company, location, remote, seniority,
                       salary_min, salary_max, tags, url, description_raw, description_clean, content_hash,
                       embedding, embedded_hash)
                   VALUES (%(id)s, %(sid)s, %(external_id)s, %(title)s, %(company)s, %(location)s, %(remote)s,
                       %(seniority)s, %(salary_min)s, %(salary_max)s, %(tags)s, %(url)s, '', %(description_clean)s,
                       'snapshot', %(vec)s, 'snapshot')""",
                [{**j, "sid": src[j["source"]], "vec": v} for j, v in zip(jobs, vecs, strict=True)])
        c.execute("ANALYZE jobs")
    return EVAL_URL
