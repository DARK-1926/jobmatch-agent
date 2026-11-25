# Design

## Stack choices
Everything follows the spec's stack. A few specific decisions, with the reasons:
- **psycopg 3 with plain SQL, no ORM.** Every query can be read in the code and run under `EXPLAIN`.
- **Numbered `.sql` migrations** applied by `app/migrate.py`, which records them in `schema_migrations`. This is simpler than Alembic for a single-developer schema.
- **Celery + Redis** for the scheduled refresh. Beat runs inside the worker (`-B`), which is fine with one worker; more than one worker would need a separate beat process.
- **Embeddings:** `BAAI/bge-small-en-v1.5` (384 dimensions, set by `EMBED_DIM`). Queries get bge's instruction prefix and documents do not. Tests use a deterministic "fake" hashed bag-of-words embedder (`EMBED_BACKEND=fake`), so CI never downloads a model.
- **Postgres 16.16 + pgvector 0.8.7** (`pgvector/pgvector:pg16` image).

## ER diagram
```mermaid
erDiagram
    sources ||--o{ jobs : has
    sources ||--o{ ingest_runs : logs
    users ||--o{ preferences : has
    users ||--o{ conversations : has
    users ||--o{ feedback : gives
    conversations ||--o{ messages : contains
    conversations ||--o{ tool_calls : logs
    jobs ||--o{ feedback : receives
    sources { int id PK  text name UK  text attribution }
    jobs { bigint id PK  int source_id FK  text external_id  text content_hash  vector embedding  text embedded_hash  tsvector tsv  bool is_active  timestamptz first_seen_at  timestamptz last_seen_at  timestamptz updated_at }
    ingest_runs { bigint id PK  int source_id FK  text status  int fetched  int inserted  int updated  int unchanged  int deactivated  int embedded }
    users { text id PK }
    preferences { text user_id PK  text key PK  jsonb value }
    conversations { bigint id PK  text user_id FK  text summary }
    messages { bigint id PK  bigint conversation_id FK  text role  text content  bool summarized }
    tool_calls { bigint id PK  bigint conversation_id FK  text tool  jsonb arguments  text error  int latency_ms }
    feedback { bigint id PK  text user_id FK  bigint job_id FK  smallint vote }
    events { bigint id PK  text kind  jsonb data }
    eval_runs { bigint id PK  text git_commit  jsonb config  jsonb metrics }
```
Key constraints: `UNIQUE (source_id, external_id)` on jobs (the upsert key), `UNIQUE (user_id, job_id)` on feedback (the latest vote wins), CHECKs on vote, status, role and preference key, and `salary_min <= salary_max`.

## Change detection (ingest)
`content_hash` = sha256 of title, company, location, remote, sorted tags, whitespace-normalised clean description and salary. For each fetched posting:
- **new** `external_id`: insert;
- **same hash**: only touch `last_seen_at` (and reactivate it if it had been deactivated);
- **different hash**: update the row.

Postings of that source that are not in the fetch get `is_active = false`, but only when the fetch returned at least one row, because an empty fetch more likely means an outage. Embedding is a separate step: `embedded_hash IS DISTINCT FROM content_hash`, so only new or changed rows are re-embedded.
Evidence: `docs/evidence/ingest_run1.txt`, `ingest_run2.txt`, `ingest_counts.txt` (run 1: 992 inserted and 992 embedded; run 2: 992 unchanged and 0 embedded; 992 rows total, 992 unique).

## Retrieval
- **dense**: `ORDER BY embedding <=> :q` (cosine distance) over active rows with filters, `SET LOCAL hnsw.ef_search`.
- **keyword**: `websearch_to_tsquery('english', q)` against a generated, weighted `tsv` column (title A, tags B, description C), ranked by `ts_rank_cd`. If the AND query matches nothing (typos, long vague queries), it retries with an OR of the words.
- **hybrid**: run both with a pool of `CANDIDATE_K` (default 50) and fuse with RRF (`app/retrieval/rrf.py`, k = `RRF_K`, default 60). RRF uses ranks only, because cosine distance and ts_rank_cd are on different scales, so adding raw scores would need tuning per query.
- Mode is set by `SEARCH_MODE` or the `mode` field per request.

## Query plans (real `EXPLAIN (ANALYZE, BUFFERS)`, 992 rows, run 25 Nov 2026)
Command: `python -m scripts.explain`. Full output is in `docs/evidence/explain.txt`.

| Query | Plan chosen | Execution time |
|---|---|---|
| Dense + `remote = true`, k=10 | Index Scan on partial index `jobs_active_remote` (156 rows), then top-N heapsort by distance | 2.013 ms |
| Dense, no extra filter, k=10 | Seq Scan (992 rows) + top-N heapsort | 7.600 ms |
| Dense, seqscan and bitmapscan disabled | Index Scan on `jobs_active_updated` (still not HNSW) | 7.161 ms |
| Keyword `'python backend'` | Bitmap Index Scan on `jobs_tsv_gin` (41 rows) then Bitmap Heap Scan | 1.640 ms |
| Active jobs changed since last run | Index Scan Backward on partial index `jobs_active_updated` | 0.262 ms |

What each index does:
- `jobs_tsv_gin` (GIN on `tsv`) turns `tsv @@ query` into an index lookup instead of parsing every row's text.
- `jobs_active_updated` (btree on `updated_at WHERE is_active`) serves "what changed since the last run" and, because it is partial, is a cheap way to list only active rows.
- `jobs_active_remote` (btree on `remote WHERE is_active`) narrows the remote filter before the distance sort.
- `jobs_embedding_hnsw` (HNSW, `vector_cosine_ops`) is an approximate nearest-neighbour graph.

**Honest note on HNSW:** at 992 rows the planner never chose the HNSW index for our dense query, because the `is_active` filter makes exact scans cheaper. In `psql`, with no `WHERE` clause and `enable_seqscan=off`, it does use `jobs_embedding_hnsw` (checked by hand on 25 Nov 2026). At this size an exact scan gives 100% recall in about 2–8 ms, so it is the right plan. HNSW starts to pay off at roughly tens of thousands of rows or more, and then filtered queries need pgvector's `hnsw.iterative_scan` (pgvector ≥ 0.8) so a selective filter doesn't starve the top-k. The `ef_search` ablation in docs/EVAL.md measures this.

## Ranking (see app/ranking.py)
`score = Σ weight_i × feature_i` with named features in [0, 1]: semantic (the retrieval rank scaled linearly: 1.0 for first), roles (a preferred role appears in the title), skills (the fraction of preferred skills found in the text), location, remote, seniority (1.0 exact, 0.5 one step away), salary, feedback (direct vote ± 0.5 × average vote on the same company, clipped to [-1, 1]) and blocklist (subtracted with weight 1.0). Weights live in config (`W_*`). Every result carries `contributions`, so the UI can show the reason for its position.

## Agent
OpenAI-compatible `chat.completions` with `tools`. The loop (`app/agent/loop.py`):
1. load preferences, rolling summary and recent turns;
2. call the model; run any tool calls (each inside a savepoint, logged to `tool_calls`); return errors to the model as `{"error": ...}`;
3. stop when the model answers without tools or when `AGENT_MAX_ITERATIONS` is reached;
4. one more JSON-mode call (`app/agent/matcher.py`) turns the shortlist into `MatchResult`s. On a Pydantic validation error it retries with the error text, up to 2 times; retries and failures are counted in `events`;
5. every evidence quote is checked verbatim against the job text after whitespace normalisation, and the grounded/total counts are stored.

Memory: `preferences` (one row per user and key; list keys merge), and `messages` with a rolling `conversations.summary`. Once more than `HISTORY_TURNS` messages are unsummarised, the oldest are folded into the summary, so prompts stay bounded and a returning session still has context.
