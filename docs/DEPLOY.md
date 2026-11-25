# Deploy guide (free tier)

**Status: not deployed.** Nothing has been put online. Deploying needs an account that only the student can create, and making the app public needs their explicit OK.

## What runs where
| Piece | Local (docker compose) | Free-tier option |
|---|---|---|
| API + static UI | `app` service, port 8000 | Render "Web Service" from this repo's Dockerfile |
| Postgres 16 + pgvector | `db` service (`pgvector/pgvector:pg16`) | Neon free tier (pgvector supported: `CREATE EXTENSION vector`) or Render Postgres |
| Redis + Celery worker/beat | `redis` + `worker` services | Optional. Without a worker, call `POST /admin/refresh` from a free cron service (e.g. cron-job.org) every 6 h |
| LLM | Gemini API (free tier) or local Ollama | Gemini only. Ollama needs a GPU machine, which no free host offers |

## Steps (Render + Neon)
1. **Neon:** create a project, copy its connection string, and in its SQL editor run `CREATE EXTENSION vector;`.
2. **Render:** New → Web Service → connect the GitHub repo → environment "Docker".
3. Set these environment variables in Render (never in the repo):
   - `DATABASE_URL` = the Neon string (with `?sslmode=require`)
   - `LLM_API_KEY`, `LLM_MODEL=gemini-3.5-flash`, `JUDGE_MODEL=gemini-3.5-flash-lite`
   - `ADMIN_TOKEN` = a long random string
   - `ARBEITNOW_PAGES=3`, `JOBICY_COUNT=100`
4. Once deployed, open the Render shell and run `python -m app.migrate` then `python -m app.ingest.pipeline`.
5. Check `GET /health` → `{"status":"ok"}` and `GET /ready` → `active_jobs > 0`.
6. Schedule the refresh: a cron job that sends `POST https://<app>/admin/refresh` with the header `x-admin-token: <ADMIN_TOKEN>` every 6 hours.

## Free-tier limits to know
- **Render free web services sleep after inactivity.** The first request after sleeping takes about a minute, which the demo should mention.
- **Memory:** the image loads `bge-small-en-v1.5` with CPU torch. Memory use in the container has **not been measured**; if it exceeds Render's free RAM, set `EMBED_MODEL=sentence-transformers/all-MiniLM-L6-v2` (smaller, but worse in docs/EVAL.md) or use a paid instance.
- **Gemini free tier:** about 20 requests a day for some models (we hit this limit on 25 Nov 2026). A public demo will run out quickly. The per-session rate limit (`RATE_LIMIT_PER_MIN`) protects the API, not the quota.
- **Rate limiting** is in-memory per process. Running more than one instance would need it moved to Redis.

## Before making it public
- Change `ADMIN_TOKEN` from `change-me` (admin endpoints refuse `change-me` anyway).
- Keep source attribution visible (each card already shows it).
- Decide whether the conversations stored in `messages` need a deletion policy before real users arrive.
