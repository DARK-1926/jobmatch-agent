# On Windows without make, run the commands after each target directly (see README).
PY ?= python

.PHONY: up down migrate ingest test lint eval label run

up:
	docker compose up -d --build

down:
	docker compose down

migrate:
	$(PY) -m app.migrate

ingest:
	$(PY) -m app.ingest.pipeline

run:
	$(PY) -m uvicorn app.main:app --reload --port 8000

test:
	$(PY) -m pytest -q

lint:
	$(PY) -m ruff check app eval tests
	$(PY) -m mypy app

eval:
	$(PY) -m eval.run_eval

label:
	$(PY) -m eval.label
