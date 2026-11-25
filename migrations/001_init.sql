-- 001_init: full schema. Plain SQL so every table and index is visible.
CREATE EXTENSION IF NOT EXISTS vector;

-- array_to_string is only STABLE, but generated columns need IMMUTABLE functions.
-- Joining text with a space really is immutable, so we wrap it.
CREATE OR REPLACE FUNCTION tags_to_text(tags TEXT[]) RETURNS TEXT
    LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$ SELECT array_to_string(tags, ' ') $$;

CREATE TABLE IF NOT EXISTS sources (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,          -- 'arbeitnow', 'jobicy'
    base_url    TEXT NOT NULL,
    attribution TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id            BIGSERIAL PRIMARY KEY,
    source_id     INT NOT NULL REFERENCES sources(id),
    external_id   TEXT NOT NULL,
    title         TEXT NOT NULL,
    company       TEXT NOT NULL DEFAULT '',
    location      TEXT NOT NULL DEFAULT '',
    remote        BOOLEAN NOT NULL DEFAULT FALSE,
    seniority     TEXT,                         -- intern/junior/mid/senior/lead, guessed from title
    salary_min    INT,
    salary_max    INT,
    tags          TEXT[] NOT NULL DEFAULT '{}',
    url           TEXT NOT NULL,
    description_raw   TEXT NOT NULL,            -- original HTML
    description_clean TEXT NOT NULL,            -- stripped text the LLM quotes from
    posted_at     TIMESTAMPTZ,
    content_hash  TEXT NOT NULL,                -- sha256 of the fields we embed
    embedding     vector(384),                  -- dimension must match EMBED_DIM
    embedded_hash TEXT,                         -- hash the embedding was made from
    tsv           tsvector GENERATED ALWAYS AS (
                    setweight(to_tsvector('english', coalesce(title,'')), 'A') ||
                    setweight(to_tsvector('english', tags_to_text(tags)), 'B') ||
                    setweight(to_tsvector('english', coalesce(description_clean,'')), 'C')
                  ) STORED,
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT jobs_source_ext_uniq UNIQUE (source_id, external_id),
    CONSTRAINT salary_order CHECK (salary_min IS NULL OR salary_max IS NULL OR salary_min <= salary_max)
);
-- dense search over active jobs
CREATE INDEX IF NOT EXISTS jobs_embedding_hnsw ON jobs USING hnsw (embedding vector_cosine_ops);
-- keyword search
CREATE INDEX IF NOT EXISTS jobs_tsv_gin ON jobs USING gin (tsv);
-- "active jobs changed since last run" and filters
CREATE INDEX IF NOT EXISTS jobs_active_updated ON jobs (updated_at) WHERE is_active;
CREATE INDEX IF NOT EXISTS jobs_active_remote ON jobs (remote) WHERE is_active;

CREATE TABLE IF NOT EXISTS ingest_runs (
    id           BIGSERIAL PRIMARY KEY,
    source_id    INT NOT NULL REFERENCES sources(id),
    started_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at  TIMESTAMPTZ,
    status       TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running','ok','failed')),
    fetched      INT NOT NULL DEFAULT 0,
    inserted     INT NOT NULL DEFAULT 0,
    updated      INT NOT NULL DEFAULT 0,
    unchanged    INT NOT NULL DEFAULT 0,
    deactivated  INT NOT NULL DEFAULT 0,
    embedded     INT NOT NULL DEFAULT 0,
    error        TEXT
);
CREATE INDEX IF NOT EXISTS ingest_runs_source_started ON ingest_runs (source_id, started_at DESC);

CREATE TABLE IF NOT EXISTS users (
    id         TEXT PRIMARY KEY,               -- anonymous session id from the browser
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS preferences (
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key        TEXT NOT NULL CHECK (key IN ('roles','skills','locations','remote','seniority','salary_min','blocklist')),
    value      JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, key)
);

CREATE TABLE IF NOT EXISTS conversations (
    id         BIGSERIAL PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    summary    TEXT NOT NULL DEFAULT '',        -- rolling summary of older turns
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS conversations_user ON conversations (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS messages (
    id              BIGSERIAL PRIMARY KEY,
    conversation_id BIGINT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role            TEXT NOT NULL CHECK (role IN ('user','assistant')),
    content         TEXT NOT NULL,
    summarized      BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS messages_conv ON messages (conversation_id, id);

CREATE TABLE IF NOT EXISTS tool_calls (
    id              BIGSERIAL PRIMARY KEY,
    conversation_id BIGINT REFERENCES conversations(id) ON DELETE CASCADE,
    request_id      TEXT,
    tool            TEXT NOT NULL,
    arguments       JSONB NOT NULL,
    result_preview  TEXT,
    error           TEXT,
    latency_ms      INT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS feedback (
    id         BIGSERIAL PRIMARY KEY,
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_id     BIGINT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    vote       SMALLINT NOT NULL CHECK (vote IN (-1, 1)),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, job_id)                    -- latest vote wins
);

CREATE TABLE IF NOT EXISTS events (
    id         BIGSERIAL PRIMARY KEY,
    user_id    TEXT,
    kind       TEXT NOT NULL,                   -- chat, search, feedback, match_valid, match_invalid ...
    data       JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS events_kind_time ON events (kind, created_at);

CREATE TABLE IF NOT EXISTS eval_runs (
    id         BIGSERIAL PRIMARY KEY,
    git_commit TEXT,
    kind       TEXT NOT NULL,
    config     JSONB NOT NULL,
    metrics    JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version    TEXT PRIMARY KEY,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
