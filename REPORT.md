# REPORT: JobMatch Agent (25 Nov 2026)

Phase commits:
- b46479c (1): skeleton and ingest
- 6813f72 (2): retrieval
- e350a78 (3): agent and memory
- 2f41017 (4): ranking, API and UI
- 256a1e0 (5): evaluation
- f82dfcc (6): Docker, CI and deploy guide
- Phase 7 (docs): this commit

## Verified (command → output)
| What | Command | Output |
|---|---|---|
| Unit + e2e tests | `python -m pytest -q` | `46 passed` (also in a fresh clone of the repo) |
| Lint / types | `ruff check app eval tests scripts` · `mypy app` | `All checks passed!` · `Success: no issues found in 22 source files` |
| Tests need no torch/network | pytest with `torch` and `sentence_transformers` blocked, fake LLM | `46 passed` |
| First ingest | `python -m app.ingest.pipeline` | arbeitnow 892 inserted, 892 embedded; jobicy 100 / 100 (`docs/evidence/ingest_run1.txt`) |
| Idempotent second ingest | same, run again | 892 + 100 unchanged, 0 inserted, 0 embedded; 992 rows = 992 unique (`ingest_run2.txt`, `ingest_counts.txt`) |
| Real refresh through Celery | `celery -A app.worker call app.worker.refresh` | arbeitnow: 378 new, 254 changed, 266 unchanged, 372 deactivated, 632 embedded. jobicy: 70 new, 70 deactivated, 70 embedded. 1440 rows = 1440 unique (`ingest_refresh_celery.txt`) |
| Three modes + filters | `tests/test_search.py`; live smoke script | all three modes return results with filters; EXPLAIN in `docs/evidence/explain.txt` |
| Live API with Gemini | `/health`, `/ready`, `/search`, `/chat` on a local server | ready: 992 jobs. Chat called get_preferences → save_preference ×2 → search_jobs; 0 retries; 12/12 quotes grounded; 32.3 s |
| Docker stack | `docker compose up -d --build` | app healthy, `/ready` 992 jobs, worker "ready", beat started, app container 473.5 MiB |
| Retrieval eval (test, human labels) | `python -m eval.run_eval --split test --labeler human` | hybrid+personal nDCG@10 0.818 [0.766, 0.868]; hybrid 0.781; dense 0.749; keyword 0.649. Re-run from a fresh clone gives identical metrics |
| Generation eval | `bash scripts/gen_matrix.sh` | see docs/EVAL.md (gemma4:e2b 108/121 grounded; qwen2.5:7b 22/22 valid) |
| Prompt improvement | dev split, prompt v1 vs v2, qwen2.5:7b | retries 34 → 3, p50 72.6 s → 23.5 s, grounding 0.681 → 0.829 |
| Usage counts (DB) | SQL on users/events/tool_calls/feedback | 2 users, 1 chat, 2 searches, 4 tool calls, 0 feedback: **all test traffic from the developer, no real users** |

## Written but not verified
- **GitHub Actions CI** (`.github/workflows/ci.yml`): the repo has never been pushed, so CI has never run. The local simulation (tests without torch, fake backends) passes.
- **"docker compose up + migrate + ingest from a clean clone" with a fresh, empty volume:** the stack ran from this repo's files, and the clone reproduced tests and eval, but against the existing database volume.
- **The deploy guide** (`docs/DEPLOY.md`): nothing deployed, and free-tier memory fit not measured.
- **Scheduled beat firing on its own after 6 h:** beat starts cleanly, but only a manual Celery-triggered refresh was observed.
- **`/admin/stats` over HTTP with a real token:** covered by the e2e test, but not called on the live stack because `.env` still has `ADMIN_TOKEN=change-me`, which the endpoint correctly refuses.
- **The judge spot-check** (`python -m eval.spot_check`): code exists, never run.

## Known problems
- **Dev labels are not human.** They came from the student's keyword script (agreement with human grades: 94/154 = 61%). Dev ablations (RRF k, embedding model, prompt) are relative only.
- **A process slip:** the qwen output-format bug was first diagnosed on 4 test-split queries; the fix was then measured on dev (documented in EVAL.md).
- **Prompt v2 trade-off:** it fixed qwen (34 → 3 retries) but gemma went from 22/22 to 20/22 schema-valid.
- **Judging:** the LLM judge is lenient about invented quotes (4.70/5 no-hallucination while about 11% of quotes were not in the posting), and its agreement with humans is unknown. The v1 gemma run's judging is split across gemini-3.5-flash and -flash-lite after quota errors.
- **Gemini free tier:** about 20 requests a day on gemini-2.5-flash (exhausted on 25 Nov); gemini-2.5-pro and 2.5-flash-lite return 404 for this account. The generation eval therefore used local Ollama.
- **Data:** heavily German (Arbeitnow); English-only FTS stemming; few salaries; seniority guessed from titles.
- **HNSW** is never chosen by the planner at this size for filtered queries (DESIGN.md).
- **Rate limiting** is in-memory and single-process.
- **ingest_runs durations** for runs 1–6 are wrong (`now()` is the transaction start); fixed to `clock_timestamp()` for later runs.
- **Embedding-model ablation** is biased against model B by pooling (80% unjudged).
- **Untested sources:** two candidate sources were rejected (Remotive's robots.txt disallows `/api/*`; The Muse is behind a bot challenge).

## Needs from you
1. **Labelling:** grade the dev split (404 judgments, about 55 min): `python -m eval.label --split dev`. Then re-run `make eval` so dev decisions rest on human labels.
2. **Judge spot-check:** `python -m eval.spot_check --split test` (20 samples, about 15 min). Report the agreement it prints.
3. **ADMIN_TOKEN:** set a long random value in `.env` (never commit it).
4. **GitHub:** create a repo and push, so CI runs. Tell me before anything goes public.
5. **Deploy (optional):** create Render + Neon accounts yourself, then follow docs/DEPLOY.md. I'll only help after you OK making it public.
6. **Real users:** none yet. Usage numbers stay at "test traffic only" until real people use it.
7. **Final eval re-run:** after steps 1–2, run `python -m eval.run_eval --split test --labeler human` once more and update the tables if anything changed.

## Resume bullets (numbers only from docs/EVAL.md or docs/evidence/)
- Built a job-matching agent (FastAPI, Postgres + pgvector, Celery) with hybrid dense + keyword retrieval via Reciprocal Rank Fusion. It reached nDCG@10 0.781 vs 0.649 for keyword-only on a 22-query human-labelled test set (docs/EVAL.md).
- Implemented incremental ingestion with content hashing: on a live refresh it deactivated 442 removed postings and re-embedded only the 702 new or changed ones, skipping the 296 unchanged (docs/evidence/ingest_refresh_celery.txt).
- Designed an evaluation harness with pooled human relevance labels, bootstrap confidence intervals and deterministic evidence-quote grounding. It found an LLM output-format bug; the fix cut retries from 34 to 3 and p50 latency from 72.6 s to 23.5 s (docs/EVAL.md).
- Added structured, grounded LLM output (Pydantic validation with error-feedback retries). 89.3% of evidence quotes matched the job posting word for word with a local 2B model (docs/EVAL.md).
