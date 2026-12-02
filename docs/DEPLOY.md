# Deploy guide (free tier)

**Status: not deployed.** Nothing has been put online. Deploying needs an account that only the student can create, and making the app public needs their explicit OK.

## What runs where
| Piece | Local (docker compose) | Free-tier option |
|---|---|---|
| API + static UI | `app` service, port 8000 | Hugging Face Docker Space from this repo (or a Render web service with 1 GB+ RAM) |
| Postgres 16 + pgvector | `db` service (`pgvector/pgvector:pg16`) | Neon free tier (pgvector supported: `CREATE EXTENSION vector`) or Render Postgres |
| Redis + Celery worker/beat | `redis` + `worker` services | Optional. Without a worker, call `POST /admin/refresh` from a free cron service (e.g. cron-job.org) every 6 h |
| LLM | Gemini API (free tier) or local Ollama | Gemini only. Ollama needs a GPU machine, which no free host offers |

## Steps (Hugging Face Space + Neon)
Hugging Face's free CPU Space has 16 GB RAM, which is enough for torch and the embedding model. Render's free instance (512 MB) probably is not (not measured).
1. **Neon:** create a project (free tier) and copy its connection string. The first migration runs `CREATE EXTENSION IF NOT EXISTS vector`, so nothing else is needed in Neon.
2. **Hugging Face:** New Space, SDK **Docker**, blank template, CPU basic (free). Name it `jobmatch-agent`.
3. In the Space: Settings, Variables and secrets. Add as **secrets** (never in the repo):
   - `DATABASE_URL` = the Neon string (ends with `?sslmode=require`)
   - `LLM_API_KEY` = your Gemini API key
   - `ADMIN_TOKEN` = a long random string, from `python -c "import secrets; print(secrets.token_urlsafe(32))"`
   Everything else has a working default in `app/config.py`.
4. From the repo root, push: `bash scripts/deploy_hf.sh <hf-username>/jobmatch-agent`. When Git asks for a password, paste an HF access token with write permission. The image builds in a few minutes and applies migrations on start.
5. Load the index once: `curl -X POST https://<hf-username>-jobmatch-agent.hf.space/admin/refresh -H "x-admin-token: <ADMIN_TOKEN>"` (the first call also downloads about 1,400 postings and embeds them, so allow a few minutes).
6. Check `GET /health` returns `{"status":"ok"}` and `GET /ready` returns `active_jobs > 0`, then open the Space URL and run one real search.
7. Schedule the refresh: a free cron service (cron-job.org) that sends the same `POST /admin/refresh` every 6 hours.

Render (Docker web service) works the same way if you give it a paid instance with at least 1 GB RAM: set the same variables and run the migration with `python -m app.migrate` in its shell.

## Free-tier limits to know
- **Free Spaces sleep after about 48 hours without visitors.** The first request after sleeping takes a minute or two while the container starts, which the demo should mention.
- **Memory:** the image loads `bge-small-en-v1.5` with CPU torch. Memory use in the container has **not been measured**; if it ever runs out of memory, set `EMBED_MODEL=sentence-transformers/all-MiniLM-L6-v2` (smaller, but worse in docs/EVAL.md) or use a paid instance.
- **Gemini free tier:** about 20 requests a day for some models (we hit this limit on 25 Nov 2026). A public demo will run out quickly. The per-session rate limit (`RATE_LIMIT_PER_MIN`) protects the API, not the quota.
- **Rate limiting** is in-memory per process. Running more than one instance would need it moved to Redis.

## Before making it public
- Change `ADMIN_TOKEN` from `change-me` (admin endpoints refuse `change-me` anyway).
- Keep source attribution visible (each card already shows it).
- Decide whether the conversations stored in `messages` need a deletion policy before real users arrive.
