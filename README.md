# JobMatch Agent

A chat agent that finds real, current job postings for you. It ranks them for your preferences, explains each match with quotes copied from the posting, and remembers what you like across sessions.

Built as a portfolio project with an honest evaluation: every number below comes from a command that was actually run (shown next to it). The full write-up is in [docs/EVAL.md](docs/EVAL.md).

## What it does
- **Live, changing index.** Ingests public job APIs (Arbeitnow, Jobicy), upserts by `(source, external_id)`, detects changes by content hash, re-embeds only changed rows and deactivates postings that disappear. Refreshes run on a schedule (Celery beat) or via `POST /admin/refresh`.
- **Three retrieval modes.** Dense (pgvector), keyword (Postgres full-text search) and hybrid (Reciprocal Rank Fusion), switchable per request.
- **Explainable ranking.** A weighted sum of named features (role, skills, location, remote, seniority, salary, blocklist, 👍/👎 feedback). Each result shows each feature's contribution.
- **Tool-calling agent.** Any OpenAI-compatible LLM (Gemini, Ollama, Groq, OpenAI) with tools `search_jobs`, `get_job`, `save_preference`, `get_preferences` and `record_feedback`. It has an iteration cap, sends tool errors back to the model, and logs every call.
- **Structured, grounded output.** Pydantic `MatchResult` with up to 2 retries that feed the validation error back. Every evidence quote is checked word for word against the posting, and ungrounded quotes are flagged in the UI.

## Architecture
```mermaid
flowchart LR
    UI[static/index.html<br/>chat + match cards + 👍/👎] -->|/chat /feedback| API[FastAPI app]
    API --> AG[Agent loop<br/>app/agent/loop.py]
    AG -->|tool calls| T[Tools: search_jobs, get_job,<br/>save/get_preferences, record_feedback]
    AG -->|chat + JSON| LLM[(OpenAI-compatible LLM<br/>Gemini / Ollama)]
    T --> R[Retrieval: dense / keyword / hybrid RRF]
    T --> RK[Ranking: weighted named features]
    R --> PG[(Postgres 16 + pgvector<br/>jobs, prefs, messages, feedback, events)]
    W[Celery worker + beat] -->|every 6 h| ING[Ingest: fetch, hash, upsert,<br/>deactivate, re-embed changed]
    ING --> SRC[Arbeitnow API<br/>Jobicy API]
    ING --> PG
    W --- RD[(Redis)]
```

## Quickstart
Needs Docker Desktop and Python 3.11.
```bash
cp .env.example .env            # put your LLM key in LLM_API_KEY (or point LLM_BASE_URL at Ollama)
docker compose up -d --build    # db (port 55433), redis (56380), app (8000), worker
python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt   # Linux/macOS: .venv/bin/pip
python -m app.migrate           # make migrate
python -m app.ingest.pipeline   # make ingest  (first run downloads the embedding model)
open http://localhost:8000
```
`make` targets: `up migrate ingest test lint eval label`. On Windows without `make`, run the command after each target in the Makefile.

Tests need no network and no API key: `python -m pytest -q` uses a fake embedder and a scripted fake LLM.

## Results (from docs/EVAL.md)
**Retrieval: test split, 22 queries, 393 hand-graded judgments.** Command `python -m eval.run_eval --split test --labeler human`, 2026-11-25, snapshot of 992 jobs. Values are the mean [95% bootstrap CI].

| System | nDCG@10 | Recall@10 | MRR |
|---|---|---|---|
| keyword (FTS) | 0.649 [0.549, 0.744] | 0.471 | 0.932 |
| dense (bge-small) | 0.749 [0.696, 0.802] | 0.582 | 0.977 |
| hybrid (RRF k=60) | 0.781 [0.723, 0.840] | 0.625 | 0.955 |
| hybrid + personalisation | 0.818 [0.766, 0.868] | 0.642 | 0.977 |

Hybrid beats keyword. The other gains are in the right direction but their CIs overlap, so they are not claimed as significant.

**Generation: test split, local Ollama, Gemini judge.** Command `python -m eval.gen_eval --split test`, 2026-11-25.

| Generator | Schema-valid | Quotes found verbatim | p50 latency | Judge no-hallucination (1–5, n=20) |
|---|---|---|---|---|
| gemma4:e2b | 20/22 | 108/121 (0.893) | 11.4 s | 4.70 |
| qwen2.5:7b | 22/22 | 50/61 (0.820) | 19.1 s | 3.40 |

**Ingest change detection** (`docs/evidence/`):
- A second run over the same feed changed nothing (992 unchanged, 0 re-embedded).
- A refresh 6 hours later through Celery deactivated 442 postings and re-embedded only the 702 new or changed ones.

**Measured improvement:** showing the output format as a JSON example cut qwen2.5:7b's retries from 34 to 3 and its p50 latency from 72.6 s to 23.5 s (dev split). The same change made gemma slightly less reliable. Details are in EVAL.md.

## Project layout
```
app/            config, db, migrate, embed, ranking, schemas, llm, main (API), worker (Celery)
app/ingest/     sources (API fetchers), clean (HTML → text), pipeline (upsert, hash, deactivate, embed)
app/retrieval/  rrf (pure function), search (dense / keyword / hybrid SQL)
app/agent/      loop, tools, memory, matcher (structured output + grounding)
migrations/     numbered .sql files
eval/           queries, pools, labels, snapshot, metrics, run_eval, gen_eval, label CLI, rubric
tests/          ingest, search, rrf, metrics, ranking, schema, agent, API e2e (fake LLM)
docs/           DESIGN, EVAL, DATA_SOURCES, DEPLOY, INTERVIEW_PREP, evidence/
```

## Limitations
- **Data skews to Germany.** Arbeitnow is mostly German postings (many in German), and Jobicy is remote-only. Keyword search uses the English stemmer, so German text matches less well.
- **Small evaluation.** 22 test queries give wide confidence intervals. Only the test split has human labels; the dev split uses labels from a keyword script that matched human grades 61% of the time.
- **The LLM judge has not been checked against humans.** The 20-sample spot-check is not run, and on grounding it is more lenient than the deterministic quote check.
- **Free-tier LLM limits.** Gemini's free tier allowed about 20 requests a day for some models, so the generation eval ran on local Ollama.
- **HNSW is not used at this size.** With about 1k rows Postgres picks exact scans for filtered queries (EXPLAIN output in DESIGN.md).
- **Single-process rate limit.** Rate limiting is in memory; multiple instances would need Redis.
- **Not deployed** (needs the owner's account; see docs/DEPLOY.md). There are no real users yet, so `/admin/stats` only shows test traffic.
- **Landing-page film frames are not in the repo** (over 300 MB). Without them `/` shows the page with a plain background; the chat UI at `/app` and the API are unaffected.

## Next steps
- Human-label the dev split, then re-tune on dev with real labels.
- Run the judge spot-check (`python -m eval.spot_check`) and report agreement.
- A cross-encoder re-ranker with an ablation; near-duplicate detection across sources.
- A German text-search config (or `simple`) for German postings, measured on the German queries.
- Deploy (Render + Neon) and collect real feedback.

## Data and attribution
Job data comes from [Arbeitnow](https://www.arbeitnow.com) and [Jobicy](https://jobicy.com) via their public APIs. Each card links to the original posting and names its source. See [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).
